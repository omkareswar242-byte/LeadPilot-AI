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


    def test_hosted_public_demo_isolates_identity_and_hides_crm(self):
        from hosted_demo import SCENARIOS
        host = 'leadpilot.onrender.com'
        url = f'https://{host}'
        # Even if local CRM credentials were mistakenly configured, hosted mode cannot read them.
        mock_crm = Mock(side_effect=AssertionError('CRM must not be queried'))
        opener = Mock(side_effect=lambda *a, **k: io.BytesIO(b'{"score":"Hot","route":"booking_invite"}'))
        app = create_app(self.url,self.key,opener,'https://demo.supabase.co','private-key',mock_crm,hosted_host=host)
        client = app.test_client()
        headers = {'Origin': url}
        self.assertEqual(client.get('/healthz',base_url=url).status_code, 200)
        workspace = client.get('/api/workspace',base_url=url)
        self.assertTrue(workspace.json['hosted'])
        self.assertFalse(workspace.json['connected'])
        mock_crm.assert_not_called()
        payload = {'source':'website','event_id':'test-event','form':{'message':SCENARIOS['hot'][1],'email':'hot-demo@example.test','name':'not-used','phone':'not-used'}}
        self.assertEqual(client.post('/api/lead',json=payload,base_url=url).status_code, 403)
        invalid = {**payload, 'form':{**payload['form'],'email':'real@example.com'}}
        self.assertEqual(client.post('/api/lead',json=invalid,base_url=url,headers=headers).status_code,400)
        invalid = {**payload, 'form':{**payload['form'],'message':'custom message'}}
        self.assertEqual(client.post('/api/lead',json=invalid,base_url=url,headers=headers).status_code,400)
        opener.assert_not_called()
        first = client.post('/api/lead',json=payload,base_url=url,headers=headers)
        self.assertEqual(first.status_code,200)
        self.assertNotIn(self.key.encode(),first.data)
        scoped = json.loads(opener.call_args.args[0].data)
        self.assertNotEqual(scoped['event_id'],payload['event_id'])
        self.assertNotEqual(scoped['form']['email'],payload['form']['email'])
        self.assertNotIn('not-used',json.dumps(scoped))
        # Replay and booking reply use the same isolated identity; another browser gets a different one.
        client.post('/api/lead',json=payload,base_url=url,headers=headers)
        self.assertEqual(json.loads(opener.call_args.args[0].data),scoped)
        booking = {**payload,'event_id':'booking-event','slot_choice':'A','form':{**payload['form'],'message':'I choose option A.'}}
        client.post('/api/lead',json=booking,base_url=url,headers=headers)
        booked = json.loads(opener.call_args.args[0].data)
        self.assertEqual(booked['form']['email'],scoped['form']['email'])
        self.assertEqual(booked['slot_choice'],'A')
        second = app.test_client()
        second.post('/api/lead',json=payload,base_url=url,headers=headers)
        self.assertNotEqual(json.loads(opener.call_args.args[0].data)['form']['email'],scoped['form']['email'])
        for _ in range(9):
            self.assertEqual(client.post('/api/lead',json=payload,base_url=url,headers=headers).status_code,200)
        self.assertEqual(client.post('/api/lead',json=payload,base_url=url,headers=headers).status_code,429)

    def test_demo_global_rate_limit(self):
        from hosted_demo import DemoLimiter
        limiter = DemoLimiter(per_session=2,total=3,window_s=10)
        self.assertTrue(limiter.allow('a',now=1))
        self.assertTrue(limiter.allow('a',now=2))
        self.assertFalse(limiter.allow('a',now=3))
        self.assertTrue(limiter.allow('b',now=4))
        self.assertFalse(limiter.allow('c',now=5))
        self.assertTrue(limiter.allow('c',now=15))


if __name__=='__main__':unittest.main()
