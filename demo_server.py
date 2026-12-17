"""Optional localhost demo UI. No external packages; credentials stay server-side.

Set LEADPILOT_WEBHOOK_URL and LEADPILOT_WEBHOOK_KEY in your terminal, then run:
  python demo_server.py
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import getpass, json, os, urllib.request, urllib.error
from urllib.parse import urlsplit

HTML = Path(__file__).with_name('dashboard.html')

class DemoHandler(BaseHTTPRequestHandler):
    def send_json(self, status, data):
        body=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers();self.wfile.write(body)

    def do_GET(self):
        if self.path not in ('/','/index.html'):
            self.send_json(404,{'error':'Not found'});return
        page=HTML.read_bytes()
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(page)))
        self.end_headers();self.wfile.write(page)

    def do_POST(self):
        if self.path!='/api/lead':self.send_json(404,{'error':'Not found'});return
        # Only this local page can use the proxy. It cannot forward to arbitrary URLs.
        origin=self.headers.get('Origin')
        if origin and origin!='http://127.0.0.1:8787':self.send_json(403,{'error':'Invalid origin'});return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=20_000:raise ValueError('Invalid request size')
            payload=json.loads(self.rfile.read(length))
            if payload.get('source') not in ('website','instagram') or not payload.get('event_id'):raise ValueError('Invalid lead payload')
        except (ValueError,TypeError,AttributeError):
            self.send_json(400,{'error':'Invalid demo request'});return
        request=urllib.request.Request(self.server.webhook_url,json.dumps(payload).encode(),headers={'Content-Type':'application/json','X-LeadPilot-Key':self.server.webhook_key},method='POST')
        try:
            with urllib.request.urlopen(request,timeout=150) as response:
                result=json.load(response)
            self.send_json(200,result)
        except urllib.error.HTTPError as exc:
            self.send_json(exc.code,{'error':f'Workflow returned HTTP {exc.code}; check n8n executions.'})
        except (urllib.error.URLError,TimeoutError,ValueError):
            self.send_json(502,{'error':'Workflow unavailable or returned an invalid response.'})

if __name__=='__main__':
    webhook_url=os.environ.get('LEADPILOT_WEBHOOK_URL') or input('Published n8n webhook URL: ').strip()
    parsed=urlsplit(webhook_url)
    if parsed.scheme!='https' and parsed.hostname not in ('localhost','127.0.0.1'):
        raise SystemExit('Use HTTPS for a remote webhook.')
    if not parsed.hostname or not parsed.path.startswith('/webhook/'):
        raise SystemExit('Use the published /webhook/ URL, not /webhook-test/.')
    webhook_key=os.environ.get('LEADPILOT_WEBHOOK_KEY') or getpass.getpass('Webhook secret (hidden): ')
    if not webhook_key:raise SystemExit('Webhook secret is required.')
    server=ThreadingHTTPServer(('127.0.0.1',8787),DemoHandler)
    server.webhook_url=webhook_url;server.webhook_key=webhook_key
    print('LeadPilot demo dashboard: http://127.0.0.1:8787',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
