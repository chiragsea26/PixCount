"""Run the Render WSGI routes over loopback with disposable data."""
import base64
import http.client
import json
import os
import secrets
import threading
import unittest
from urllib.parse import urlencode
from wsgiref.simple_server import make_server

os.environ['COUNTER_DB'] = ':memory:'
from counter_app.cloud import Dashboard, counter


class RenderTest(unittest.TestCase):
    def test_cloud(self):
        origin = 'https://pixcount.example.org'
        password = secrets.token_urlsafe(24)
        with self.assertRaises(ValueError):
            Dashboard(origin, '')
        app = Dashboard(origin, password)
        server = make_server('127.0.0.1', 0, app)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def request(path, body=None, headers=None, status=200):
            with_connection = http.client.HTTPConnection(*server.server_address, timeout=10)
            try:
                with_connection.request('GET' if body is None else 'POST', path, body, headers or {})
                response = with_connection.getresponse()
                data = response.read()
                self.assertEqual(response.status, status, path)
                if status == 303:
                    return response.getheader('Set-Cookie')
                if response.getheader('Content-Type') == 'application/json':
                    return json.loads(data)
                return data
            finally:
                with_connection.close()

        self.assertTrue(request('/healthz')['ok'])
        self.assertIn(b'Dashboard password', request('/'))
        request('/config', status=403)
        request('/open/invalid', status=404)
        login = urlencode({'password':password})
        request('/login', login, status=403)
        request('/login','password=wrong',{'Origin':origin},401)
        cookie = request('/login', login, {'Origin':origin}, 303)
        self.assertIn('Secure; HttpOnly; SameSite=Strict', cookie)
        owner = {'Cookie':cookie.split(';')[0], 'X-Counter-App':'controller'}
        self.assertIn(b'Pix Count', request('/', headers=owner))
        config = request('/config', headers=owner)
        self.assertTrue(config['cloudHost'])
        self.assertTrue(config['mobile'].startswith(origin+'/phone#'))
        full = {'X-Key':config['mobile'].split('#')[1]}
        self.assertFalse(request('/config', headers=full)['cloudHost'])
        request('/backup', headers=full, status=404)
        self.assertIn('format', request('/backup', headers=owner))
        link = request('/camera-invite', '1', owner)['link']
        self.assertTrue(link.startswith(origin + '/camera#'))
        self.assertTrue(request('/camera-qr', headers=owner).startswith(b'\x89PNG'))
        pairing = request('/camera-join','1',{'X-Key':link.split('#')[1]})
        sender = {'X-Key':pairing['sender']}
        request('/config', headers={**owner, **sender}, status=403)
        request('/camera-pair', pairing['code'], owner)
        seq = request('/listen','a'*32,owner)
        frame = base64.b64decode(counter.sample()['photo'].split(',')[1])
        request('/send/live-test', frame, sender)
        self.assertEqual(request('/frame/'+str(seq), headers={**owner,'Accept':'image/jpeg'}), frame)
        self.assertIsInstance(request('/detect/0/0.35', frame, owner), list)
        event = dict(listener='a'*32, id='b'*32, level='urgent', message='Over target')
        self.assertTrue(request('/camera-alert', json.dumps(event),owner))
        self.assertEqual(request('/camera-state', headers=sender)['alerts'][0]['message'], event['message'])
        request('/unpair','1', owner)
        request('/camera-state', headers=sender, status=403)
        request('/config', headers=full, status=403)
        request('/logout','', {**owner,'Origin':origin},303)
        request('/config', headers=owner, status=403)


if __name__ == '__main__':
    unittest.main()
