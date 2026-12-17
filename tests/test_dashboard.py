"""Offline Flask test-client smoke tests; the real n8n service is not called."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.url='https://example.test/webhook/leadpilot-v2'
        self.key='offline-test-only'
        self.opener=Mock(return_value=io.BytesIO(b'{"score":"Hot","route":"booking_invite"}'))
        self.client=create_app(self.url,self.key,self.opener).test_client()

    def test_dashboard_and_proxy(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200);self.assertIn(b'LeadPilot AI',page.data);self.assertNotIn(self.key.encode(),page.data)
        page.close()
        self.assertEqual(self.client.post('/api/lead',json={}).status_code,400)
        payload={'source':'website','event_id':'synthetic-1','form':{'message':'demo','email':'demo@example.test'}}
        denied=self.client.post('/api/lead',json=payload,headers={'Origin':'https://other.example'});self.assertEqual(denied.status_code,403)
        result=self.client.post('/api/lead',json=payload,headers={'Origin':'http://127.0.0.1:8787'});self.assertEqual(result.status_code,200)
        self.assertEqual(result.json['score'],'Hot');self.assertNotIn(self.key.encode(),result.data)
        outgoing=self.opener.call_args.args[0];self.assertEqual(outgoing.full_url,self.url)
        self.assertEqual(outgoing.get_header('X-leadpilot-key'),self.key)
        self.assertEqual(json.loads(outgoing.data),payload)


    def test_workspace_and_evaluation(self):
        workspace = self.client.get('/api/workspace')
        self.assertEqual(workspace.json['mode'], 'session')
        self.assertFalse(workspace.json['connected'])
        self.assertEqual(workspace.json['leads'], [])
        evaluation = self.client.get('/api/evaluation')
        self.assertEqual(evaluation.status_code, 200)
        self.assertTrue(evaluation.json['available'])
        self.assertEqual({v['variant'] for v in evaluation.json['variants']}, {'v1','v2'})
        for asset in ('/static/dashboard.css','/static/dashboard.js'):
            with self.client.get(asset) as response:
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(self.key.encode(), response.data)

    def test_crm_read_projection_masks_contacts(self):
        crm_key = 'offline-crm-secret'
        def mock_crm(call, timeout):
            self.assertEqual(call.get_method(), 'GET')
            self.assertEqual(call.get_header('Apikey'), crm_key)
            data = [{'id':'synthetic-id','email':'demo@example.test','phone':'1234567890','instagram_id':'private-id','score':'Hot','status':'Booking Pending'}] if '/leads?' in call.full_url else []
            return io.BytesIO(json.dumps(data).encode())
        client = create_app(self.url, self.key, self.opener, 'https://demo.supabase.co', crm_key, mock_crm).test_client()
        result = client.get('/api/workspace')
        self.assertTrue(result.json['connected'])
        self.assertEqual(result.json['leads'][0]['contact'], 'd***@example.test')
        for secret in (crm_key, self.key, 'demo@example.test','1234567890','private-id'):
            self.assertNotIn(secret.encode(),result.data)


    def test_crm_http_error_is_diagnostic_without_secret(self):
        import urllib.error
        def failed_crm(call, timeout):
            raise urllib.error.HTTPError(call.full_url, 403, 'Forbidden', {}, None)
        client = create_app(self.url, self.key, self.opener, 'https://demo.supabase.co', 'offline-crm-secret', failed_crm).test_client()
        result = client.get('/api/workspace')
        self.assertFalse(result.json['connected'])
        self.assertIn('leads (HTTP 403)',result.json['error'])
        self.assertNotIn(b'offline-crm-secret',result.data)


if __name__=='__main__':unittest.main()
