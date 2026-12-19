"""Single-instance WSGI service behind Render's HTTPS endpoint."""
from collections import deque
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
import json
import os
import secrets
import threading
import time
from urllib.parse import parse_qs, quote, urlsplit
from wsgiref.headers import Headers

from . import counter
from .paths import WEB


COOKIE = '__Host-pixcount'
COOKIE_FLAGS = '; Path=/; Secure; HttpOnly; SameSite=Strict'
SESSION_AGE = 12 * 3600


class Dashboard:
    def __init__(self, url, password):
        self.origin = url.rstrip('/')
        address = urlsplit(self.origin)
        if (address.scheme != 'https' or not address.hostname or address.username
                or address.path or address.query or address.fragment):
            raise ValueError('Set RENDER_EXTERNAL_URL to the public HTTPS origin.')
        if not 16 <= len(password.strip()) <= 256:
            raise ValueError('Set PIXCOUNT_PASSWORD in Render Environment to a unique 16–256 character password.')
        self.password = password.encode()
        self.lock = threading.Lock()
        self.sessions = {}
        self.failures = deque()
        counter.mobile = self.origin + '/phone#' + counter.phone_key

    def __call__(self, environ, start_response):
        return CloudRequest(self, environ, start_response).dispatch()

    def login(self, password):
        with self.lock:
            now = time.monotonic()
            while self.failures and self.failures[0] < now - 60:
                self.failures.popleft()
            if len(self.failures) >= 10:
                return 429, ''
            if not secrets.compare_digest(password.encode(), self.password):
                self.failures.append(now)
                return 401, ''
            self.sessions = {k:v for k,v in self.sessions.items() if v > now}
            if len(self.sessions) >= 32:
                self.sessions.pop(next(iter(self.sessions)))
            sid = secrets.token_urlsafe(32)
            self.sessions[sid] = now + SESSION_AGE
            return 200, sid


class CloudRequest(counter.Routes):
    def __init__(self, dashboard, environ, start_response):
        self.dashboard = dashboard
        self.start_response = start_response
        self.command = environ['REQUEST_METHOD']
        self.path = environ['PATH_INFO']
        # WSGI has already decoded the request path. The detector decodes it once.
        if self.path.startswith('/world/'):
            self.path = quote(self.path.encode('latin1'))
        self.rfile = environ['wsgi.input']
        self.headers = Headers([(k[5:].replace('_','-'), v) for k,v in environ.items()
                                if k.startswith('HTTP_')])
        self.headers['Content-Length'] = environ.get('CONTENT_LENGTH') or '0'
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get('Cookie', ''))
        except CookieError:
            cookies.clear()
        self.sid = cookies[COOKIE].value if COOKIE in cookies else ''
        self.credential = self.headers.get('X-Key', '')
        with dashboard.lock:
            self.signed_in = dashboard.sessions.get(self.sid, 0) > time.monotonic()
        # Never promote a restricted camera request using ambient browser cookies.
        self.cloud_host = (self.signed_in and not self.credential
                           and self.headers.get('X-Counter-App') == 'controller')

    def phone_request(self):
        return not self.cloud_host

    def pc_origin(self):
        return self.cloud_host

    def authorized(self):
        return self.cloud_host or secrets.compare_digest(self.credential.encode(), counter.phone_key.encode())

    def reply(self, data, kind='application/json', status=200, headers=None):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        fields = {'Content-Type':kind, 'Content-Length':str(len(body)), 'Cache-Control':'no-store',
                  'X-PixCount-Cloud':'1',
                  'Referrer-Policy':'no-referrer', 'X-Frame-Options':'DENY',
                  'X-Content-Type-Options':'nosniff',
                  'Permissions-Policy':'camera=(self), microphone=(), geolocation=()'}
        fields.update(headers or {})
        self.start_response(f'{status} {HTTPStatus(status).phrase}', [(k,str(v)) for k,v in fields.items()])
        return [b'' if self.command == 'HEAD' else body]

    def sign_in_page(self, status=200):
        message = {401:'Incorrect password.',429:'Too many attempts. Try again in a minute.'}.get(status,'')
        page = (WEB/'login.html').read_bytes().replace(b'<!--message-->',message.encode())
        return self.reply(page, 'text/html; charset=utf-8', status)

    def dispatch(self):
        if self.path == '/healthz':
            return self.reply({'ok':True})
        if self.path.startswith('/open/'):
            return self.reply({}, status=404)
        if self.command in ('GET','HEAD'):
            if self.path == '/' and not self.signed_in:
                return self.sign_in_page()
            if self.path == '/phone':
                self.path = '/'
            return self.do_GET()
        if self.command != 'POST':
            return self.reply({}, status=405)
        if self.path in ('/login','/logout'):
            if self.headers.get('Sec-Fetch-Site') != 'same-origin' and self.headers.get('Origin') != self.dashboard.origin:
                return self.reply({}, status=403)
            if self.path == '/login':
                size = int(self.headers['Content-Length'])
                if not 0 < size <= 4096:
                    return self.sign_in_page(401)
                form = parse_qs(self.rfile.read(size).decode(errors='replace'))
                status, sid = self.dashboard.login(form.get('password',[''])[0])
                if status != 200:
                    return self.sign_in_page(status)
                cookie = f'{COOKIE}={sid}{COOKIE_FLAGS}'
            else:
                with self.dashboard.lock:
                    self.dashboard.sessions.pop(self.sid, None)
                cookie = f'{COOKIE}={COOKIE_FLAGS}; Max-Age=0'
            return self.reply(b'', status=303, headers={'Location':'/', 'Set-Cookie':cookie})
        return self.do_POST()


def serve():
    app = Dashboard(os.getenv('RENDER_EXTERNAL_URL',''), os.getenv('PIXCOUNT_PASSWORD',''))
    from waitress import serve as run_wsgi
    port = int(os.getenv('PORT','10000'))
    counter.cv.setNumThreads(1)
    threading.Thread(target=counter.report_worker, args=(counter.db,counter.stopping), daemon=True).start()
    print(f'Pix Count cloud service listening on port {port}', flush=True)
    run_wsgi(app, host='0.0.0.0', port=port, threads=6, max_request_body_size=128*1024*1024)
