"""Local Flask dashboard connecting the browser to the authenticated n8n webhook.

The browser never receives the webhook key. n8n handles qualification and CRM.
"""
import getpass
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request, send_file


def create_app(webhook_url, webhook_key, opener=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=20_000, TRUSTED_HOSTS=['localhost', '127.0.0.1'])
    send_request = opener or urllib.request.urlopen
    ui = Path(__file__).with_name('dashboard.html')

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
    print('LeadPilot Flask dashboard: http://127.0.0.1:8787', flush=True)
    create_app(url, key).run(host='127.0.0.1', port=8787, debug=False)


if __name__ == '__main__':
    main()
