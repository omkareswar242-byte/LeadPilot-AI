"""Local Flask dashboard connecting the browser to the authenticated n8n webhook.

The browser never receives the webhook key. n8n handles qualification and CRM.
"""
import getpass
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from flask import Flask, jsonify, request, send_file


def create_app(webhook_url, webhook_key, opener=None, supabase_url=None, supabase_key=None, crm_opener=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=20_000, TRUSTED_HOSTS=['localhost', '127.0.0.1'])
    send_request = opener or urllib.request.urlopen
    read_crm = crm_opener or urllib.request.urlopen
    ui = Path(__file__).with_name('dashboard.html')

    class CRMReadError(Exception):
        pass

    def crm_rows(table, fields, order='created_at.desc', limit=250):
        params=urlencode({'select':fields,'order':order,'limit':limit})
        call=urllib.request.Request(f'{supabase_url.rstrip("/")}/rest/v1/{table}?{params}', headers={'apikey':supabase_key,'Accept':'application/json'})
        try:
            with read_crm(call,timeout=15) as response:
                rows=json.load(response)
        except urllib.error.HTTPError as error:
            hint = 'Check the Supabase server-side secret and service_role table grants.' if error.code in (401,403) else 'Check the project URL, SQL schema and service status.'
            message = f'CRM read failed for {table} (HTTP {error.code}). {hint}'
            error.close()
            raise CRMReadError(message) from None
        except (urllib.error.URLError, TimeoutError):
            raise CRMReadError(f'Network error reading {table}. Check the Supabase project connection.') from None
        if not isinstance(rows,list):raise ValueError('Invalid CRM response')
        return rows

    @app.get('/api/workspace')
    def workspace():
        """Optional read-only CRM projection; no service key or raw log input leaves Flask."""
        if not supabase_url or not supabase_key:
            return jsonify(mode='session',connected=False,leads=[],activity=[],actions=[],consultations=[],errors=[])
        try:
            rows=crm_rows('leads','id,name,email,phone,instagram_id,sources,company,location,qualification,score,reason,confidence,signals,owner,status,opted_out,messages_sent,clarification_count,created_at,updated_at','updated_at.desc')
            for row in rows:
                email=row.pop('email',None)
                phone=row.pop('phone',None)
                instagram=row.pop('instagram_id',None)
                row['contact']=email[:1]+'***@'+email.split('@')[-1] if email else ('***'+phone[-4:] if phone else ('Instagram identity' if instagram else 'No contact'))
            activity=crm_rows('activity_log','id,lead_id,event_type,event_key,created_at',limit=100)
            actions=crm_rows('action_log','id,lead_id,event_key,action,message,delivery_status,created_at',limit=100)
            consultations=crm_rows('consultations','id,lead_id,platform,slot_preference,status,created_at',limit=100)
            errors=crm_rows('error_queue','id,event_key,stage,error_message,retryable,resolved,created_at',limit=100)
            return jsonify(mode='crm',connected=True,leads=rows,activity=activity,actions=actions,consultations=consultations,errors=errors,limit=250)
        except CRMReadError as error:
            return jsonify(mode='session',connected=False,error=str(error),leads=[],activity=[],actions=[],consultations=[],errors=[])
        except (ValueError,KeyError,TypeError):
            return jsonify(mode='session',connected=False,error='CRM returned an unexpected response. Check the project schema.',leads=[],activity=[],actions=[],consultations=[],errors=[])

    @app.get('/api/evaluation')
    def evaluation():
        """Expose measured aggregate results, not private request headers."""
        result_file=Path(__file__).with_name('evaluation')/'results.json'
        if not result_file.exists():return jsonify(available=False,variants=[])
        try:
            runs=json.loads(result_file.read_text(encoding='utf-8'))
            return jsonify(available=True,variants=[run['summary'] for run in runs])
        except (OSError,ValueError,KeyError,TypeError):
            return jsonify(available=False,variants=[])

    @app.get('/')
    def dashboard():
        response = send_file(ui, mimetype='text/html')
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.post('/api/lead')
    def process_lead():
        # This is a localhost-only demo. Do not allow other sites to use the proxy.
        if request.headers.get('Origin') not in (None, 'http://127.0.0.1:8787', 'http://localhost:8787'):
            return jsonify(error='Invalid origin'), 403
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.get('source') not in ('website', 'instagram') or not payload.get('event_id'):
            return jsonify(error='Invalid demo request'), 400

        outbound = urllib.request.Request(
            webhook_url,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'X-LeadPilot-Key': webhook_key},
            method='POST',
        )
        try:
            with send_request(outbound, timeout=150) as response:
                result = json.load(response)
            return jsonify(result)
        except urllib.error.HTTPError as error:
            return jsonify(error=f'Workflow returned HTTP {error.code}; inspect n8n executions.'), error.code
        except (urllib.error.URLError, TimeoutError, ValueError):
            return jsonify(error='Workflow unavailable or returned an invalid response.'), 502

    return app


def main():
    url = os.environ.get('LEADPILOT_WEBHOOK_URL') or input('Published n8n webhook URL: ').strip()
    parsed = urlsplit(url)
    if parsed.scheme != 'https' and parsed.hostname not in ('localhost', '127.0.0.1'):
        raise SystemExit('Use HTTPS for a remote webhook.')
    if not parsed.hostname or not parsed.path.startswith('/webhook/'):
        raise SystemExit('Use the published /webhook/ URL, not /webhook-test/.')
    key = os.environ.get('LEADPILOT_WEBHOOK_KEY') or getpass.getpass('Webhook secret (hidden): ')
    if not key:
        raise SystemExit('Webhook secret is required.')
    supabase_url=os.environ.get('SUPABASE_URL','').strip()
    supabase_key=os.environ.get('SUPABASE_SECRET_KEY','')
    if supabase_url:
        crm=urlsplit(supabase_url)
        if crm.scheme!='https' or not crm.hostname or not crm.hostname.endswith('.supabase.co') or crm.path not in ('','/'):
            raise SystemExit('SUPABASE_URL must be the HTTPS Supabase project URL.')
        if not supabase_key:
            supabase_key=getpass.getpass('Supabase secret key for read-only CRM dashboard (hidden): ')
    print('LeadPilot Flask dashboard: http://127.0.0.1:8787', flush=True)
    create_app(url,key,supabase_url=supabase_url,supabase_key=supabase_key).run(host='127.0.0.1',port=8787,debug=False)


if __name__ == '__main__':
    main()
