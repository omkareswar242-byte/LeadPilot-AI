// The model extracts evidence; these functions own scores and actions.
const empty = () => ({need:'',service_fit:'unknown',budget:'',timeline:'',urgency:'unknown',decision_maker:'unknown',company:'',location:'',interest:'unknown',need_evidence:'',budget_evidence:'',timeline_evidence:'',decision_evidence:'',interest_evidence:''});
function validateQualification(raw, evidenceText) {
  const expected = empty();
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw Error('expected a JSON object');
  for (const key of Object.keys(expected)) if (typeof raw[key] !== 'string' || raw[key].length > 600) throw Error('invalid or missing field: '+key);
  for (const key of Object.keys(raw)) if (!(key in expected)) throw Error('unexpected key: '+key);
  const enums={service_fit:['yes','no','unknown'],urgency:['urgent','later','unknown'],decision_maker:['yes','no','unknown'],interest:['genuine','browsing','out_of_scope','unknown']};
  for (const key of Object.keys(enums)) if (!enums[key].includes(raw[key])) throw Error('invalid enum: '+key);
  const checked={...raw};
  const supported = key => checked[key] && evidenceText.toLowerCase().includes(checked[key].toLowerCase());
  if (!supported('need_evidence')) {checked.need='';checked.service_fit='unknown';checked.need_evidence='';}
  if (!supported('budget_evidence')) {checked.budget='';checked.budget_evidence='';}
  if (!supported('timeline_evidence')) {checked.timeline='';checked.urgency='unknown';checked.timeline_evidence='';}
  if (!supported('decision_evidence')) {checked.decision_maker='unknown';checked.decision_evidence='';}
  if (!supported('interest_evidence')) {checked.interest='unknown';checked.interest_evidence='';}
  // Company/location are accepted only when grounded in the source text.
  for (const key of ['company','location']) if (checked[key] && !evidenceText.toLowerCase().includes(checked[key].toLowerCase())) checked[key]='';
  return checked;
}
function mergeQualification(old, latest) {
  const merged={...empty(),...old};
  for (const [field,evidence] of [['need','need_evidence'],['budget','budget_evidence'],['timeline','timeline_evidence'],['decision_maker','decision_evidence'],['interest','interest_evidence']]) {
    if (latest[evidence]) {merged[field]=latest[field];merged[evidence]=latest[evidence];if(field==='need')merged.service_fit=latest.service_fit;if(field==='timeline')merged.urgency=latest.urgency;}
  }
  for(const key of ['company','location']) if(latest[key]) merged[key]=latest[key];
  return merged;
}
function decide(event, captured, qualification, meta={}) {
  const lead=captured.lead;
  const q=mergeQualification(lead.qualification,qualification||empty());
  q.company=event.company||lead.company||q.company; q.location=event.location||lead.location||q.location;
  const signals={service_fit:q.service_fit==='yes'&&!!q.need, budget:!!q.budget, urgent:q.urgency==='urgent', decision_maker:q.decision_maker==='yes', genuine_interest:q.interest==='genuine', contact:!!(lead.email||lead.phone||lead.instagram_id)};
  const weights={service_fit:30,budget:20,urgent:20,decision_maker:15,genuine_interest:10,contact:5};
  const points=Object.keys(weights).reduce((sum,key)=>sum+(signals[key]?weights[key]:0),0);
  const clearlyCold=q.service_fit==='no'||['browsing','out_of_scope'].includes(q.interest);
  let score=clearlyCold?'Cold':(signals.service_fit&&signals.genuine_interest&&signals.budget&&signals.urgent&&signals.decision_maker&&points>=85?'Hot':((signals.service_fit||signals.genuine_interest)?'Warm':'Cold'));
  let confidence=clearlyCold?0.90:score==='Hot'?0.95:score==='Warm'?0.78:0.35;
  if (!signals.contact) confidence=Math.min(confidence,0.55);
  let route,status,message=null,reason=`${points}/100; supported signals: ${Object.keys(signals).filter(k=>signals[k]).join(', ')||'none'}`;
  if(event.safety==='opt_out'||lead.opted_out) {route='opt_out';status='Opted-out';reason='Opt-out request: no further automated contact';score='Cold';confidence=0.95;}
  else if(event.safety!=='normal'||captured.identity_conflict||meta.model_error||lead.status==='Handed Over') {route='human_review';status='Handed Over';reason='Human review: '+(captured.identity_conflict?'conflicting identities':meta.model_error?'qualification unavailable':event.safety!=='normal'?event.safety:'existing handover');confidence=0.30;if(event.safety==='injection'){score='Cold';}}
  else if(lead.status==='Closed') {route='park';status='Closed';}
  else if(lead.awaiting_slot && event.slot_choice && score==='Hot') {route='booking_confirmed';status='Closed';message=`Demo only: Google Meet consultation booking recorded for option ${event.slot_choice} (${event.slot_choice==='A'?'morning':'afternoon'}). No actual calendar invite or meeting link has been created.`;}
  else if(score==='Hot'&&signals.contact) {route='booking_invite';status='Booking Pending';message='Thanks for sharing your requirements. Would you prefer option A (morning) or option B (afternoon) for a Google Meet consultation? These are preferences, not confirmed slots.';}
  else if(clearlyCold) {route='park';status='Parked';}
  else if (!signals.contact) {route='human_review';status='Handed Over';reason+='; no usable contact';}
  else if(event.stage!=='clarification_timeout' && lead.clarification_count<2 && (!signals.service_fit||!signals.budget||q.urgency==='unknown')) {
    route='clarify';status='Awaiting Clarification';
    const questions=[];if(!signals.service_fit)questions.push('What technology service are you looking for?');if(!signals.budget)questions.push('What is your approximate budget range?');if(q.urgency==='unknown')questions.push('When would you like to start?');
    message='Thanks for reaching out. '+questions[0];
  }
  else if(confidence<0.65) {route='human_review';status='Handed Over';reason+='; low evidence confidence';}
  else if(score==='Warm') {route='warm_followup';status='Follow-up Sent';const service=/chatbot|automation|\bai\b/i.test(q.need)?'AI and automation':/website|web app/i.test(q.need)?'web development':/software|app/i.test(q.need)?'software development':'technology services';message=`Thanks for your interest in ${service}. We would be happy to discuss your requirements and next steps. Would you like to continue the conversation?`;}
  else {route='park';status='Parked';}
  return {qualification:q,score,confidence,reason,signals:{...signals,points},route,status,message,slot_choice:event.slot_choice,model:meta.model||'not_called',prompt_version:event.prompt_version,usage:meta.usage||{},model_error:meta.model_error||null,simulate_delivery_failure:event.simulate_delivery_failure};
}
if(typeof module!=='undefined')module.exports={empty,validateQualification,mergeQualification,decide};
