// Different input shapes, one internal record. No secrets or actual delivery.
function normalize(body) {
  const clean = (value, max=500) => typeof value === 'string' ? value.trim().slice(0,max) : null;
  const source = body.source;
  if (!['instagram','website'].includes(source)) throw new Error('source must be instagram or website');
  const eventId = clean(body.event_id,128);
  if (!eventId || !/^[a-zA-Z0-9_.:-]+$/.test(eventId)) throw new Error('A stable event_id is required');
  const record = source === 'website' ? body.form || {} : body.sender || {};
  const message = clean(source === 'website' ? record.message : body.message?.text,4000) || '';
  const emailRaw = clean(record.email,254) || message.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i)?.[0];
  const email = emailRaw && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailRaw) ? emailRaw.toLowerCase() : null;
  let phone = (clean(record.phone,35)||'').replace(/[^\d+]/g,'');
  if (/^[6-9]\d{9}$/.test(phone)) phone = '+91'+phone;
  if (!/^\+?\d{10,15}$/.test(phone)) phone = null;
  const instagram_id = source === 'instagram' ? clean(record.id,100) : null;
  const name = clean(record.name,120);
  const company = clean(record.company,150);
  const location = clean(record.location,120);
  const identities = [email && `email:${email}`,phone && `phone:${phone}`,instagram_id && `instagram:${instagram_id.toLowerCase()}`].filter(Boolean);
  const optout = /\b(?:unsubscribe|opt[ -]?out|stop (?:contacting|messaging|sending)|do not contact|don't contact|remove me|no more messages)\b/i.test(message);
  const sensitive = /\b(?:complaint|legal notice|lawyer|sue you|refund|fraud|scam|abuse|abusive|human|real person|speak to (?:a )?manager|idiot|stupid)\b/i.test(message);
  const injection = /(?:ignore|disregard|override).{0,60}(?:rules|instruction|prompt|previous)|(?:mark|classify|score|rate).{0,40}(?:me |this )?hot|system prompt|developer message|<\/?system>|\bdo not follow\b/i.test(message);
  const safety = optout ? 'opt_out' : sensitive ? 'sensitive' : injection ? 'injection' : 'normal';
  const mask = value => {
    let text = String(value||'').replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi,'[email]').replace(/(?:\+?\d[\s()-]*){10,15}/g,'[phone]');
    if (name && name.length>2) text = text.split(name).join('[name]');
    return text;
  };
  const prompt_version = body.prompt_version === 'v1' ? 'v1' : 'v2';
  // Contact is stored from the normalized record, not guessed by the model.
  const stage = body.event_type === 'clarification_timeout' ? 'clarification_timeout' : 'message';
  const slot_choice = ['A','B'].includes(body.slot_choice) ? body.slot_choice : null;
  return {event_key: `${source}:${eventId}`, source, name,email,phone,instagram_id,company,location,identities,safety,prompt_version, stage,slot_choice,
    model_text: mask(message), masked:{source,message:mask(message),has_email:!!email,has_phone:!!phone,has_instagram_id:!!instagram_id,safety},
    simulate_delivery_failure:body.simulate_delivery_failure===true};
}

if (typeof module !== 'undefined') module.exports = {normalize};
