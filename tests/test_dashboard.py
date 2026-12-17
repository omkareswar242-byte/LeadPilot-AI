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


if __name__=='__main__':unittest.main()
