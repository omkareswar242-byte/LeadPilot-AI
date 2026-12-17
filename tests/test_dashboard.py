"""Offline dashboard proxy smoke test; no real webhook or CRM is contacted."""
import http.client
import io
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from demo_server import DemoHandler

class DemoTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), DemoHandler)
        self.server.webhook_url = 'https://example.test/webhook/leadpilot-v2'
        self.server.webhook_key = 'offline-test-only'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
    def call(self, method, path, body=None):
        client=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        client.request(method,path,body=body,headers={'Content-Type':'application/json'})
        response=client.getresponse(); result=response.read(); status=response.status; client.close()
        return status,result
    def test_dashboard_and_proxy(self):
        status, html=self.call('GET','/')
        self.assertEqual(status,200);self.assertIn(b'LeadPilot AI',html);self.assertNotIn(b'offline-test-only',html)
        status,_=self.call('POST','/api/lead',b'{}');self.assertEqual(status,400)
        payload={'source':'website','event_id':'synthetic-1','form':{'message':'demo','email':'demo@example.test'}}
        fake=io.BytesIO(b'{"score":"Hot","route":"booking_invite"}')
        with patch('demo_server.urllib.request.urlopen',return_value=fake) as outbound:
            status,raw=self.call('POST','/api/lead',json.dumps(payload));self.assertEqual(status,200)
            self.assertEqual(json.loads(raw)['score'],'Hot');self.assertNotIn(b'offline-test-only',raw)
            req=outbound.call_args.args[0];self.assertEqual(req.full_url,self.server.webhook_url)
            self.assertEqual(req.get_header('X-leadpilot-key'),'offline-test-only')

if __name__=='__main__':unittest.main()
