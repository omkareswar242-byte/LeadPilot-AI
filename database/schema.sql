-- LeadPilot AI: run once in the Supabase SQL editor of a NEW project.
-- All records in this assignment are synthetic. No public/anonymous access.
create table if not exists public.leads (
  id uuid primary key default gen_random_uuid(),
  name text, email text, phone text, instagram_id text,
  sources text[] not null default '{}', company text, location text,
  qualification jsonb not null default '{}', score text check (score in ('Hot','Warm','Cold')),
  reason text, confidence numeric check (confidence between 0 and 1),
  signals jsonb not null default '{}', owner text not null default 'AI Workflow',
  status text not null default 'New', opted_out boolean not null default false,
  messages_sent integer not null default 0 check (messages_sent between 0 and 4),
  clarification_count integer not null default 0 check (clarification_count between 0 and 2),
  awaiting_slot boolean not null default false,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.lead_identities (
  identity text primary key, lead_id uuid not null references public.leads(id)
);
create table if not exists public.lead_events (
  event_key text primary key, lead_id uuid references public.leads(id),
  source text not null, state text not null default 'processing',
  masked_input jsonb not null, result jsonb,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.activity_log (
  id bigint generated always as identity primary key, lead_id uuid references public.leads(id),
  event_key text, event_type text not null, details jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create table if not exists public.action_log (
  id bigint generated always as identity primary key, lead_id uuid references public.leads(id),
  event_key text not null unique references public.lead_events(event_key),
  action text not null, message text, delivery_status text not null,
  created_at timestamptz not null default now()
);
create table if not exists public.error_queue (
  id bigint generated always as identity primary key, event_key text,
  stage text not null, error_message text not null, retryable boolean not null default true,
  resolved boolean not null default false, created_at timestamptz not null default now()
);
create table if not exists public.consultations (
  id uuid primary key default gen_random_uuid(), lead_id uuid references public.leads(id),
  event_key text not null unique references public.lead_events(event_key),
  platform text not null default 'Google Meet', slot_preference text not null,
  status text not null default 'SIMULATED', created_at timestamptz not null default now()
);

-- Status rules are enforced by the database, not the LLM.
create or replace function public.enforce_lead_status() returns trigger language plpgsql as $$
begin
  if new.status = old.status then return new; end if;
  if old.status = 'Opted-out' then raise exception 'Opted-out lead cannot transition'; end if;
  if new.status in ('Opted-out','Handed Over') then return new; end if;
  if (old.status = 'New' and new.status = 'Qualifying')
    or (old.status in ('Awaiting Clarification','Booking Pending','Follow-up Sent','Parked') and new.status = 'Qualifying')
    or (old.status = 'Qualifying' and new.status = 'Scored')
    or (old.status = 'Scored' and new.status in ('Awaiting Clarification','Booking Pending','Follow-up Sent','Parked','Closed'))
  then return new; end if;
  raise exception 'Invalid lead status transition: % -> %', old.status, new.status;
end; $$;
drop trigger if exists enforce_lead_status on public.leads;
create trigger enforce_lead_status before update of status on public.leads
for each row execute function public.enforce_lead_status();

-- Atomic capture: the event key is idempotent; stable identity keys deduplicate leads.
-- A shared lock keeps the small demo safe when two webhook requests arrive together.
create or replace function public.capture_lead(p_event jsonb) returns jsonb
language plpgsql set search_path = public as $$
declare
  existing public.lead_events%rowtype; lead public.leads%rowtype;
  identity_keys text[]; matches uuid[]; key text; conflict boolean := false;
begin
  perform pg_advisory_xact_lock(312902);
  select * into existing from public.lead_events where event_key = p_event->>'event_key';
  if found then
    -- Resume a failed or stale unfinished event; completed events are never reprocessed.
    if existing.state='failed' or (existing.state='processing' and existing.updated_at < now()-interval '5 minutes') then
      update public.lead_events set state='processing',updated_at=now() where event_key=existing.event_key;
      select * into lead from public.leads where id=existing.lead_id;
      return jsonb_build_object('duplicate_event',false,'lead',to_jsonb(lead),'identity_conflict',false);
    end if;
    return jsonb_build_object('duplicate_event',true,'result',existing.result,'state',existing.state,'lead_id',existing.lead_id);
  end if;
  select coalesce(array_agg(value), '{}') into identity_keys from jsonb_array_elements_text(p_event->'identities');
  select coalesce(array_agg(distinct lead_id), '{}') into matches from public.lead_identities where identity=any(identity_keys);
  conflict := cardinality(matches) > 1;
  if cardinality(matches) = 1 then
    select * into lead from public.leads where id = matches[1];
    update public.leads set sources = array(select distinct unnest(sources || array[p_event->>'source'])),
      name=coalesce(name,p_event->>'name'), email=coalesce(email,p_event->>'email'), phone=coalesce(phone,p_event->>'phone'),
      instagram_id=coalesce(instagram_id,p_event->>'instagram_id'), company=coalesce(company,p_event->>'company'),
      location=coalesce(location,p_event->>'location'), updated_at=now() where id=lead.id returning * into lead;
  else
    insert into public.leads(name,email,phone,instagram_id,sources,company,location)
    values(p_event->>'name',p_event->>'email',p_event->>'phone',p_event->>'instagram_id',array[p_event->>'source'],p_event->>'company',p_event->>'location') returning * into lead;
  end if;
  if not conflict then
    foreach key in array identity_keys loop
      insert into public.lead_identities(identity,lead_id) values(key,lead.id) on conflict do nothing;
    end loop;
  end if;
  if p_event->>'safety' = 'opt_out' and not lead.opted_out then
    update public.leads set opted_out=true,status='Opted-out',owner='Human',updated_at=now() where id=lead.id returning * into lead;
  end if;
  insert into public.lead_events(event_key,lead_id,source,masked_input) values(p_event->>'event_key',lead.id,p_event->>'source',p_event->'masked');
  insert into public.activity_log(lead_id,event_key,event_type,details) values(lead.id,p_event->>'event_key','captured',jsonb_build_object('source',p_event->>'source','matched_identity',cardinality(matches)=1,'identity_conflict',conflict));
  return jsonb_build_object('duplicate_event',false,'lead',to_jsonb(lead),'identity_conflict',conflict);
end; $$;

-- Atomically update CRM, write the audit, and log a SIMULATED action once per event.
create or replace function public.finish_lead(p_event_key text,p_decision jsonb) returns jsonb
language plpgsql set search_path = public as $$
declare ev public.lead_events%rowtype; lead public.leads%rowtype;
  route text; msg text; target text; delivery text := 'not_applicable'; reply jsonb;
begin
  perform pg_advisory_xact_lock(312902);
  select * into ev from public.lead_events where event_key=p_event_key;
  if not found then raise exception 'Unknown event'; end if;
  if ev.state='completed' then return ev.result; end if;
  select * into lead from public.leads where id=ev.lead_id for update;
  route := p_decision->>'route'; msg := p_decision->>'message'; target := p_decision->>'status';
  if lead.opted_out then route := 'opt_out'; msg := null; target := 'Opted-out';
  elsif lead.status='Handed Over' then route := 'human_review'; msg := null; target := 'Handed Over';
  elsif lead.status='Closed' then route := 'park'; msg := null; target := 'Closed';
  elsif msg is not null and lead.messages_sent >= 4 then route := 'human_review'; msg := null; target := 'Handed Over'; end if;
  if lead.status not in ('Opted-out','Handed Over','Closed') then
    update public.leads set status='Qualifying' where id=lead.id;
    update public.leads set status='Scored' where id=lead.id;
  end if;
  if msg is not null then
    if coalesce((p_decision->>'simulate_delivery_failure')::boolean,false) then
      -- Exhausted simulated delivery retries. No message is marked sent.
      insert into public.error_queue(event_key,stage,error_message) values(p_event_key,'delivery','Simulation: delivery unavailable after 3 attempts');
      route := 'human_review'; target := 'Handed Over'; delivery := 'failed'; msg := null;
    else delivery := 'simulated'; end if;
  end if;
  update public.leads set qualification=coalesce(p_decision->'qualification','{}'),
    score=p_decision->>'score', reason=p_decision->>'reason',confidence=(p_decision->>'confidence')::numeric,
    signals=coalesce(p_decision->'signals','{}'),status=target,
    owner=case when target in ('Handed Over','Opted-out') then 'Human' else 'AI Workflow' end,
    messages_sent=messages_sent+case when msg is not null then 1 else 0 end,
    clarification_count=clarification_count+case when route='clarify' and msg is not null then 1 else 0 end,
    awaiting_slot=route='booking_invite',updated_at=now() where id=lead.id returning * into lead;
  insert into public.action_log(lead_id,event_key,action,message,delivery_status) values(lead.id,p_event_key,route,msg,delivery);
  if route='booking_confirmed' then
    insert into public.consultations(lead_id,event_key,slot_preference) values(lead.id,p_event_key,p_decision->>'slot_choice');
  end if;
  if p_decision->>'model_error' is not null then
    insert into public.error_queue(event_key,stage,error_message) values(p_event_key,'qualification',p_decision->>'model_error');
  end if;
  insert into public.activity_log(lead_id,event_key,event_type,details) values(lead.id,p_event_key,'decision',p_decision-'message');
  reply := jsonb_build_object('lead_id',lead.id,'score',lead.score,'confidence',lead.confidence,'reason',lead.reason,'status',lead.status,'route',route,'message',msg,'delivery',delivery,'qualification',lead.qualification,'signals',lead.signals,'messages_sent',lead.messages_sent,'prompt_version',p_decision->>'prompt_version','model',p_decision->>'model','usage',p_decision->'usage');
  update public.lead_events set state='completed',result=reply,updated_at=now() where event_key=p_event_key;
  return reply;
end; $$;

create or replace function public.record_workflow_error(p_event_key text,p_stage text,p_message text) returns void
language plpgsql set search_path=public as $$
begin
  insert into public.error_queue(event_key,stage,error_message) values(p_event_key,p_stage,left(p_message,300));
  update public.lead_events set state='failed',updated_at=now() where event_key=p_event_key and state='processing';
end; $$;

-- Only the n8n server-side service credential can use the CRM or RPCs.
alter table public.leads enable row level security;
alter table public.lead_identities enable row level security;
alter table public.lead_events enable row level security;
alter table public.activity_log enable row level security;
alter table public.action_log enable row level security;
alter table public.error_queue enable row level security;
alter table public.consultations enable row level security;
revoke all on function public.capture_lead(jsonb) from public,anon,authenticated;
revoke all on function public.finish_lead(text,jsonb) from public,anon,authenticated;
grant execute on function public.capture_lead(jsonb) to service_role;
grant execute on function public.finish_lead(text,jsonb) to service_role;
revoke all on function public.record_workflow_error(text,text,text) from public,anon,authenticated;
grant execute on function public.record_workflow_error(text,text,text) to service_role;

-- New Supabase projects may not automatically grant table and sequence privileges.
-- Give only the server-side workflow role the operations used by these RPCs.
grant usage on schema public to service_role;
grant select, insert, update on public.leads, public.lead_events to service_role;
grant select, insert on public.lead_identities, public.activity_log, public.action_log, public.error_queue, public.consultations to service_role;
grant usage, select on sequence public.activity_log_id_seq, public.action_log_id_seq, public.error_queue_id_seq to service_role;
