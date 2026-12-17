// Rebuild the importable n8n workflow from editable source and versioned prompts.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const normalizer=read('src/normalize.js'),decision=read('src/decision.js');
const schema=JSON.parse(read('prompts/qualification.schema.json'));
const prompts={v1:read('prompts/qualification-v1.txt'),v2:read('prompts/qualification-v2.txt')};
const nodes=[],connections={};
function add(name,type,version,position,parameters={},extra={}){const node={id:crypto.createHash('sha256').update(name).digest('hex').slice(0,32),name,type:`n8n-nodes-base.${type}`,typeVersion:version,position,parameters,...extra};nodes.push(node);return name;}
function link(from,to,out=0){connections[from]??={main:[]};connections[from].main[out]??=[];connections[from].main[out].push({node:to,type:'main',index:0});}
function code(name,pos,js){return add(name,'code',2,pos,{jsCode:js});}
function gate(name,pos,expression){return add(name,'if',2.2,pos,{conditions:{options:{caseSensitive:true,leftValue:'',typeValidation:'strict',version:2},conditions:[{id:crypto.createHash('md5').update(name).digest('hex'),leftValue:`={{ ${expression} }}`,rightValue:'',operator:{type:'boolean',operation:'true',singleValue:true}}],combinator:'and'},options:{}});}
function http(name,pos,url,body,auth='httpCustomAuth',retry=true){return add(name,'httpRequest',4.2,pos,{method:'POST',url,authentication:'genericCredentialType',genericAuthType:auth,sendBody:true,specifyBody:'json',jsonBody:`={{ JSON.stringify(${body}) }}`,options:{timeout:20000}},{retryOnFail:retry,maxTries:3,waitBetweenTries:1000,onError:'continueRegularOutput'});}
function respond(name,pos,status=200){return add(name,'respondToWebhook',1.4,pos,{respondWith:'json',responseBody:'={{ JSON.stringify($json) }}',options:{responseCode:status}});}
const rpc=name=>`={{ $('Project Settings').first().json.supabase_url.replace(/\\/$/,'') + '/rest/v1/rpc/${name}' }}`;
const gemini=`={{ 'https://generativelanguage.googleapis.com/v1beta/models/' + $('Project Settings').first().json.gemini_model + ':generateContent' }}`;
const webhook=add('Capture Webhook','webhook',2,[-480,0],{httpMethod:'POST',path:'leadpilot',authentication:'headerAuth',responseMode:'responseNode',options:{}},{webhookId:'de13e442-cded-47aa-8c7f-735ca0ad98d0'});
const config=add('Project Settings','set',3.4,[-240,0],{assignments:{assignments:[{id:'supabase-url',name:'supabase_url',value:'https://YOUR_PROJECT_REF.supabase.co',type:'string'},{id:'gemini-model',name:'gemini_model',value:'GEMINI_MODEL',type:'string'}]},includeOtherFields:true,options:{}});
const normalize=code('Normalize Payload',[0,0],normalizer+`\ntry {return [{json:{valid:true,...normalize($input.first().json.body||$input.first().json)}}];} catch(e){return [{json:{valid:false,error:e.message}}];}`);
const valid=gate('Valid Input?',[480,0],'$json.valid === true');
const invalid=respond('Invalid Request',[720,260],400);
const capture=http('Store Capture and Deduplicate',[720,-100],rpc('capture_lead'),'{p_event:$json}');
const captureGood=gate('CRM Available?',[960,-100],'$json.duplicate_event === true || !!$json.lead');
const captureError=code('Capture Error',[1200,240],`return [{json:{event_key:$('Normalize Payload').first().json.event_key,stage:'capture',error:'CRM capture failed after retries; inspect n8n execution and retry the same event ID'}}];`);
const duplicate=gate('Repeated Event?',[1200,-200],'$json.duplicate_event === true');
const duplicateCode=code('Return Existing Result',[1440,-420],`const x=$input.first().json;return [{json:{...(x.result||{}),lead_id:x.lead_id,duplicate_event:true,state:x.state}}];`);
const duplicateResponse=respond('Duplicate Response',[1680,-420]);
const needsModel=gate('Needs AI Qualification?',[1440,-120],`$('Normalize Payload').first().json.safety === 'normal' && !$json.lead.opted_out && !$json.identity_conflict && !['Handed Over','Closed'].includes($json.lead.status) && $('Normalize Payload').first().json.stage !== 'clarification_timeout' && !($json.lead.awaiting_slot && $('Normalize Payload').first().json.slot_choice)`);
const bypass=code('Skip Model for Safety or Reply',[1690,120],`return [{json:{qualification:null,model:'not_called',usage:{}}}];`);
const request=code('Prepare Gemini Request',[1680,-220],`const event=$('Normalize Payload').first().json;\nconst prompts=${JSON.stringify(prompts)};\nconst schema=${JSON.stringify(schema)};\nconst evidenceText=[event.model_text,event.company?'Company: '+event.company:'',event.location?'Location: '+event.location:''].filter(Boolean).join('\\n');\nconst body={systemInstruction:{parts:[{text:prompts[event.prompt_version]}]},contents:[{role:'user',parts:[{text:JSON.stringify({untrusted_lead_data:evidenceText})}]}],generationConfig:{temperature:0,responseMimeType:'application/json',responseJsonSchema:schema}};return [{json:{body,evidenceText}}];`);
const call=http('Gemini Qualification',[1920,-220],gemini,'$json.body','httpHeaderAuth');
const validateScript=(previous=false)=>decision+`\nconst response=$input.first().json;const evidenceText=$('Prepare Gemini Request').first().json.evidenceText;const usage=response.usageMetadata||{};const earlier=${previous?"$('Validate Output').first().json.usage||{}":"{}"};const combined={input_tokens:(usage.promptTokenCount||0)+(earlier.input_tokens||0),output_tokens:(usage.candidatesTokenCount||0)+(earlier.output_tokens||0),thinking_tokens:(usage.thoughtsTokenCount||0)+(earlier.thinking_tokens||0),calls:${previous?2:1}};try{const raw=response.candidates?.[0]?.content?.parts?.filter(p=>!p.thought).map(p=>p.text||'').join('');const object=JSON.parse(raw.replace(/^\\s*\x60\x60\x60(?:json)?\\s*/i,'').replace(/\\s*\x60\x60\x60\\s*$/,''));return [{json:{valid:true,qualification:validateQualification(object,evidenceText),model:response.modelVersion||'configured_gemini',usage:combined}}];}catch(e){return [{json:{valid:false,model:response.modelVersion||'configured_gemini',usage:combined,model_error:'Missing, malformed or invalid structured response'}}];}`;
const check=code('Validate Output',[2160,-220],validateScript());
const good=gate('Schema Valid?',[2400,-220],'$json.valid === true');
const repair=code('Prepare Repair Request',[2640,-40],`const body=JSON.parse(JSON.stringify($('Prepare Gemini Request').first().json.body));body.systemInstruction.parts[0].text+=' A previous response failed validation. Regenerate the full JSON object with every required field and no extra text.';return [{json:{body}}];`);
const retry=http('Retry Gemini Qualification',[2880,-40],gemini,'$json.body','httpHeaderAuth');
const checkRetry=code('Validate Retry',[3120,-40],validateScript(true));
const score=code('Score and Route',[3360,-220],decision+`\nconst event=$('Normalize Payload').first().json;const captured=$('Store Capture and Deduplicate').first().json;const result=$input.first().json;return [{json:decide(event,captured,result.qualification||empty(),{model:result.model,usage:result.usage,model_error:result.model_error})}];`);
const finish=http('Save Decision and Log Action',[3600,-220],rpc('finish_lead'),`{p_event_key:$('Normalize Payload').first().json.event_key,p_decision:$json}`);
const finishGood=gate('Decision Saved?',[3840,-220],'!!$json.lead_id && !!$json.route');
const done=respond('Lead Result',[4080,-340]);
const finishError=code('Finalize Error',[4080,20],`return [{json:{event_key:$('Normalize Payload').first().json.event_key,stage:'finalize',error:'CRM finalization failed after retries; retry the same event ID'}}];`);
const queue=http('Record Error Queue',[4320,240],rpc('record_workflow_error'),'{p_event_key:$json.event_key,p_stage:$json.stage,p_message:$json.error}', 'httpCustomAuth',false);
const errorResponse=code('Error Response Body',[4560,240],`return [{json:{error:'CRM temporarily unavailable; retry with the same event_id. The error is retained in n8n execution history if the CRM queue is unavailable.',event_key:$('Normalize Payload').first().json.event_key}}];`);
const unavailable=respond('Service Unavailable',[4800,240],503);
[[webhook,config],[config,normalize],[normalize,valid],[valid,capture],[valid,invalid,1],[capture,captureGood],[captureGood,duplicate],[captureGood,captureError,1],[captureError,queue],[duplicate,duplicateCode],[duplicate,needsModel,1],[duplicateCode,duplicateResponse],[needsModel,request],[needsModel,bypass,1],[request,call],[call,check],[check,good],[good,score],[good,repair,1],[repair,retry],[retry,checkRetry],[checkRetry,score],[bypass,score],[score,finish],[finish,finishGood],[finishGood,done],[finishGood,finishError,1],[finishError,queue],[queue,errorResponse],[errorResponse,unavailable]].forEach(args=>link(...args));
// Fill unused branch entries to keep import JSON valid.
for(const c of Object.values(connections))for(let i=0;i<c.main.length;i++)c.main[i]??=[];
const workflow={name:'LeadPilot AI - Capture to Action',nodes,connections,active:false,settings:{executionOrder:'v1'},pinData:{},tags:[]};
fs.writeFileSync(path.join(root,'workflows/leadpilot.json'),JSON.stringify(workflow,null,2));
console.log(`Generated ${nodes.length} n8n nodes. Configure Project Settings and attach the three credentials.`);
