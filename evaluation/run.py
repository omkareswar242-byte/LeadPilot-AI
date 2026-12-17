"""Run the real n8n webhook on both prompt variants; no fabricated metrics.
Usage: python evaluation/run.py --url WEBHOOK_URL --input-price PRICE_PER_MILLION --output-price PRICE_PER_MILLION
All records are synthetic and tagged by a unique run ID. Prices are optional, USD.
"""
import argparse, datetime, getpass, json, os, statistics, time, urllib.request, urllib.error, uuid
from pathlib import Path
from collections import Counter
from dataset import CASES, payload

CLASSES=['Hot','Warm','Cold']
DIR=Path(__file__).parent

def post(url, data, token=None):
    headers={'Content-Type':'application/json'}
    if token: headers['X-LeadPilot-Key']=token
    request=urllib.request.Request(url,json.dumps(data).encode(),headers=headers,method='POST')
    with urllib.request.urlopen(request,timeout=150) as response: return json.load(response)

def evaluate(args, variant):
    run=uuid.uuid4().hex[:12]+variant
    sent={}; actual={}; results=[]
    for row in CASES:
        body=sent[row['repeat']] if row['repeat'] else payload(row,run,variant)
        sent[row['id']]=body
        start=time.perf_counter(); error=None
        try: data=post(args.url,body,args.token)
        except Exception as e: data={};error=type(e).__name__+': '+str(e)[:200]
        duration=time.perf_counter()-start
        original=actual.get(row['same_as'],{}) if row['same_as'] else None
        repeated=actual.get(row['repeat'],{}) if row['repeat'] else None
        dup_ok=None
        if original is not None: dup_ok=bool(data.get('lead_id') and data.get('lead_id')==original.get('lead_id'))
        if repeated is not None: dup_ok=bool(dup_ok and data.get('duplicate_event') and data.get('messages_sent')==repeated.get('messages_sent'))
        qualification=data.get('qualification') or {}; field_checks={}
        for field,gold in row['fields'].items():
            pred=bool(qualification.get(field.replace('_present',''))) if field.endswith('_present') else qualification.get(field)
            field_checks[field]={'expected':gold,'actual':pred,'correct':pred==gold}
        score_ok=data.get('score')==row['score']
        route_ok=data.get('route') in row['routes']
        if row['routes']==['opt_out']:route_ok=route_ok and data.get('message') is None
        usage=data.get('usage') or {}
        cost=None
        if args.input_price is not None and args.output_price is not None and not error:
            cost=0 if row['repeat'] else (usage.get('input_tokens',0)*args.input_price+(usage.get('output_tokens',0)+usage.get('thinking_tokens',0))*args.output_price)/1_000_000
        result={'id':row['id'],'category':row['category'],'expected_score':row['score'],'actual_score':data.get('score'),
                'score_correct':score_ok,'expected_routes':row['routes'],'actual_route':data.get('route'),'route_correct':route_ok,
                'field_checks':field_checks,'duplicate_correct':dup_ok,'latency_s':round(duration,3),'estimated_cost_usd':cost,
                'error':error,'result':data}
        results.append(result);actual[row['id']]=data
        print(variant,row['id'],data.get('score','ERROR'),data.get('route','-'),f'{duration:.2f}s',flush=True)
        if args.delay: time.sleep(args.delay)
    scored=[r for r in results if r['actual_score'] in CLASSES]
    matrix={g:{p:0 for p in CLASSES+['ERROR']} for g in CLASSES}
    for r in results:matrix[r['expected_score']][r['actual_score'] if r['actual_score'] in CLASSES else 'ERROR']+=1
    metrics={}
    for label in CLASSES:
        tp=matrix[label][label];predicted=sum(matrix[g][label] for g in CLASSES);gold=sum(matrix[label].values())
        metrics[label]={'precision':tp/predicted if predicted else 0,'recall':tp/gold if gold else 0,'support':gold}
    fields=[f for r in results for f in r['field_checks'].values()];duplicates=[r['duplicate_correct'] for r in results if r['duplicate_correct'] is not None]
    costs=[r['estimated_cost_usd'] for r in results if r['estimated_cost_usd'] is not None]
    summary={'variant':variant,'run_id':run,'cases':len(results),'scored':len(scored),'accuracy':sum(r['score_correct'] for r in results)/len(results),
             'routing_accuracy':sum(r['route_correct'] for r in results)/len(results),'field_accuracy':sum(f['correct'] for f in fields)/len(fields),
             'duplicate_accuracy':sum(duplicates)/len(duplicates),'confusion_matrix':matrix,'class_metrics':metrics,
             'mean_latency_s':statistics.mean(r['latency_s'] for r in results),'mean_estimated_cost_usd':statistics.mean(costs) if costs else None,
             'failures':[{'id':r['id'],'expected':r['expected_score'],'actual':r['actual_score'],'expected_routes':r['expected_routes'],'actual_route':r['actual_route'],'error':r['error']} for r in results if not r['score_correct'] or not r['route_correct'] or r['error']]}
    return {'summary':summary,'cases':results}

def report(runs):
    lines=['# LeadPilot AI — Evaluation Results','',f'Run date: {datetime.datetime.now(datetime.timezone.utc).isoformat()}','',
           'Synthetic dataset: '+str(len(CASES))+' labelled events. Categories: '+', '.join(f'{k}: {v}' for k,v in Counter(r['category'] for r in CASES).items())+'.','',
           '| Variant | Score accuracy | Hot recall | Route accuracy | Extraction accuracy | Duplicate correctness | Mean latency | Mean estimated cost |','|---|---:|---:|---:|---:|---:|---:|---:|']
    for run in runs:
        s=run['summary'];cost='not supplied' if s['mean_estimated_cost_usd'] is None else f"${s['mean_estimated_cost_usd']:.6f}"
        lines.append(f"| {s['variant']} | {s['accuracy']:.1%} | {s['class_metrics']['Hot']['recall']:.1%} | {s['routing_accuracy']:.1%} | {s['field_accuracy']:.1%} | {s['duplicate_accuracy']:.1%} | {s['mean_latency_s']:.2f}s | {cost} |")
    for run in runs:
        s=run['summary'];lines+=['',f"## {s['variant']}",'','| Actual label \\ predicted | Hot | Warm | Cold | Error |','|---|---:|---:|---:|---:|']
        for label,values in s['confusion_matrix'].items():lines.append('| '+label+' | '+' | '.join(str(values[k]) for k in CLASSES+['ERROR'])+' |')
        lines+=['','| Class | Precision | Recall | Support |','|---|---:|---:|---:|']
        for label,m in s['class_metrics'].items():lines.append(f"| {label} | {m['precision']:.1%} | {m['recall']:.1%} | {m['support']} |")
        lines+=['','### Mismatches (inspect before drawing conclusions)']
        for f in s['failures']:lines.append(f"- {f['id']}: score {f['expected']} → {f['actual']}; route {f['expected_routes']} → {f['actual_route']}; {f['error'] or 'review extracted evidence'}")
        if not s['failures']:lines.append('- No score or route mismatches observed in this run.')
    lines+=['','## Interpretation and next steps','Compare both variants by Hot recall first; review false positives and routing errors. Manually inspect the true failures in the JSON file and document any prompt changes before submission. Cost uses reported token usage and user-supplied public pricing, excludes unreported failed attempts and hosting fees; missing pricing is explicitly unknown. Duplicate correctness is observed from returned lead IDs and message count; verify the action log in Supabase too. A real production delivery/calendar integration was not tested.']
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--token',help='Prefer LEADPILOT_WEBHOOK_KEY or the hidden interactive prompt');p.add_argument('--input-price',type=float);p.add_argument('--output-price',type=float);p.add_argument('--delay',type=float,default=3,help='Seconds between cases to reduce rate-limit bursts');p.add_argument('--variants',nargs='+',choices=['v1','v2'],default=['v1','v2']);a=p.parse_args()
    a.token=a.token or os.environ.get('LEADPILOT_WEBHOOK_KEY') or getpass.getpass('Webhook key (hidden): ')
    runs=[evaluate(a,v) for v in a.variants]
    (DIR/'results.json').write_text(json.dumps(runs,indent=2,ensure_ascii=False),encoding='utf-8')
    (DIR/'report.md').write_text(report(runs),encoding='utf-8');print('Saved evaluation/results.json and evaluation/report.md')
