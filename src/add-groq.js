// Add an optional second model provider to the exported workflow.
// Usage: node src/add-groq.js input.json output.json [--configured]
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const [input,output,...flags]=process.argv.slice(2);
if(!input||!output)throw Error('Input and output paths are required');
const keepCredentials=flags.includes('--configured');
const w=JSON.parse(fs.readFileSync(input,'utf8'));
const root=path.resolve(__dirname,'..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');
const decision=read('src/decision.js');
const schema=JSON.parse(read('prompts/qualification.schema.json'));
const prompts={v1:read('prompts/qualification-v1.txt'),v2:read('prompts/qualification-v2.txt')};
const find=name=>w.nodes.find(node=>node.name===name);
const settings=find('Project Settings').parameters.assignments.assignments;
settings.push({id:'llm-provider',name:'llm_provider',value:'groq',type:'string'},{id:'groq-model',name:'groq_model',value:'openai/gpt-oss-20b',type:'string'});
if(!keepCredentials){settings.find(x=>x.name==='supabase_url').value='https://YOUR_PROJECT_REF.supabase.co';settings.find(x=>x.name==='gemini_model').value='gemini-3.5-flash-lite';}
// Preserve the configured Gemini credential, correcting the misassigned retry credential.
if(find('Gemini Qualification').credentials) find('Retry Gemini Qualification').credentials=JSON.parse(JSON.stringify(find('Gemini Qualification').credentials));
if(!keepCredentials)for(const n of w.nodes)delete n.credentials;
// Use a new URL so the original workflow can remain published without a conflict.
w.name='LeadPilot AI - Resilient Workflow'; w.active=false; w.pinData={};
for(const key of ['id','versionId','meta','tags','nodeGroups','staticData'])delete w[key];
const trigger=find('Capture Webhook');trigger.parameters.path='leadpilot-v2';trigger.webhookId=crypto.randomUUID();
function add(name,type,version,position,parameters={},extra={}){const node={id:crypto.randomUUID(),name,type:`n8n-nodes-base.${type}`,typeVersion:version,position,parameters,...extra};w.nodes.push(node);return name;}
function gate(name,pos,expression){return add(name,'if',2.2,pos,{conditions:{options:{caseSensitive:true,leftValue:'',typeValidation:'strict',version:2},conditions:[{id:crypto.randomUUID(),leftValue:`={{ ${expression} }}`,rightValue:'',operator:{type:'boolean',operation:'true',singleValue:true}}],combinator:'and'},options:{}});}
function code(name,pos,js){return add(name,'code',2,pos,{jsCode:js});}
function http(name,pos){return add(name,'httpRequest',4.2,pos,{method:'POST',url:'https://api.groq.com/openai/v1/chat/completions',authentication:'genericCredentialType',genericAuthType:'httpHeaderAuth',sendBody:true,specifyBody:'json',jsonBody:'={{ JSON.stringify($json.body) }}',options:{timeout:20000}},{retryOnFail:true,maxTries:2,waitBetweenTries:1000,onError:'continueRegularOutput'});}
function connect(from,to,out=0){w.connections[from]??={main:[]};w.connections[from].main[out]??=[];w.connections[from].main[out].push({node:to,type:'main',index:0});}
function replace(from,out,to){w.connections[from].main[out]=[{node:to,type:'main',index:0}];}
// Default direct Groq for the outage. Set llm_provider to auto for Gemini -> Groq.
const provider=gate('Gemini Primary Mode?',[1660,-120],"$('Project Settings').first().json.llm_provider === 'auto'");
replace('Needs AI Qualification?',0,provider);
connect(provider,'Prepare Gemini Request',0);
const geminiRetryValid=gate('Gemini Retry Valid?',[3340,-40],'$json.valid === true');
replace('Validate Retry',0,geminiRetryValid);
connect(geminiRetryValid,'Score and Route',0);
const groqPrepare=code('Prepare Groq Request',[1940,430],`const event=$('Normalize Payload').first().json;
const prompts=${JSON.stringify(prompts)};
const schema=${JSON.stringify(schema)};
const evidenceText=[event.model_text,event.company?'Company: '+event.company:'',event.location?'Location: '+event.location:''].filter(Boolean).join('\\n');
const fromGemini=$('Project Settings').first().json.llm_provider==='auto';
const body={model:$('Project Settings').first().json.groq_model,messages:[{role:'system',content:prompts[event.prompt_version]},{role:'user',content:JSON.stringify({untrusted_lead_data:evidenceText})}],temperature:0,max_completion_tokens:2048,response_format:{type:'json_schema',json_schema:{name:'lead_qualification',strict:true,schema}}};
return [{json:{body,evidenceText,fromGemini}}];`);
connect(provider,groqPrepare,1);connect(geminiRetryValid,groqPrepare,1);
const groq=http('Groq Qualification',[2180,430]);connect(groqPrepare,groq);
const validate=(retry)=>decision+`\nconst response=$input.first().json;const prepared=$('Prepare Groq Request').first().json;const usage=response.usage||{};const prior=${retry?"$('Validate Groq Output').first().json.usage||{}":"{}"};const trace={input_tokens:(usage.prompt_tokens||0)+(prior.input_tokens||0),output_tokens:(usage.completion_tokens||0)+(prior.output_tokens||0),thinking_tokens:0,calls:${retry?2:1},provider:'groq',fallback_from:prepared.fromGemini?'gemini':null};try{const raw=response.choices?.[0]?.message?.content;if(typeof raw!=='string')throw Error('No content');const object=JSON.parse(raw);return [{json:{valid:true,qualification:validateQualification(object,prepared.evidenceText),model:response.model||$('Project Settings').first().json.groq_model,usage:trace}}];}catch(e){return [{json:{valid:false,model:response.model||$('Project Settings').first().json.groq_model,usage:trace,model_error:'Groq missing, malformed or invalid structured response'}}];}`;
const groqValidate=code('Validate Groq Output',[2420,430],validate(false));connect(groq,groqValidate);
const groqValid=gate('Groq Output Valid?',[2660,430],'$json.valid === true');connect(groqValidate,groqValid);
connect(groqValid,'Score and Route',0);
const groqRepair=code('Prepare Groq Repair',[2900,590],`const body=JSON.parse(JSON.stringify($('Prepare Groq Request').first().json.body));body.messages[0].content+=' The prior response was invalid. Return the full required JSON schema with grounded evidence; no extra text.';return [{json:{body}}];`);
connect(groqValid,groqRepair,1);
const groqRetry=http('Retry Groq Qualification',[3140,590]);connect(groqRepair,groqRetry);
const groqRetryValidate=code('Validate Groq Retry',[3380,590],validate(true));connect(groqRetry,groqRetryValidate);connect(groqRetryValidate,'Score and Route');
// Move the terminal section to the right of both provider paths.
for(const name of ['Score and Route','Save Decision and Log Action','Decision Saved?','Lead Result','Finalize Error','Record Error Queue','Error Response Body','Service Unavailable']){const n=find(name);n.position=[n.position[0]+420,n.position[1]];}
for(const c of Object.values(w.connections))for(let i=0;i<c.main.length;i++)c.main[i]??=[];
const names=new Set(w.nodes.map(n=>n.name));
for(const n of w.nodes)if(n.type.endsWith('.code'))new Function(n.parameters.jsCode);
for(const [from,branches] of Object.entries(w.connections)){if(!names.has(from))throw Error('Missing node '+from);for(const branch of branches.main)for(const edge of branch)if(!names.has(edge.node))throw Error('Missing destination '+edge.node);}
fs.writeFileSync(output,JSON.stringify(w,null,2));
console.log('Resilient workflow validated: '+w.nodes.length+' nodes; pinned data removed; direct Groq mode or Gemini-first auto mode.');
