"""Host and paired-camera HTTP service."""
from .reporting import workbook, daily_summary, report_worker
from . import smart
from urllib.parse import unquote
from datetime import date, timedelta
from .storage import open_store, match, decode_refs, prepare_profile, match_profile
import time
import logging, sqlite3, ipaddress, re
import base64, json, os, secrets, socket, ssl, subprocess, sys, tempfile, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2 as cv
import numpy as np

from .detection import names, detect, sample
from .paths import CLIENT_SCRIPTS, WEB_FILES, CERT_SCRIPT

token = secrets.token_urlsafe(20)
browser_session = secrets.token_urlsafe(32)
launch_ticket = secrets.token_urlsafe(32)
launch_deadline = time.monotonic()+120
launch_lock = threading.Lock()
mobile = ''
stopping=threading.Event()
phone_key = secrets.token_urlsafe(20)
db = open_store()
latest = (0,b'')
transport=threading.Condition(threading.Lock())
pending=[]
received={}
receiver_until=0
camera={}

def camera_link():
    return mobile.rsplit('/',1)[0]+'/camera#'+camera['invite']
profile_cache={}

def tls(ip):
    lines = subprocess.check_output(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(CERT_SCRIPT),ip]).splitlines()
    def der(tag,data):
        n=len(data)
        return bytes([tag])+(bytes([n]) if n<128 else b'\x82'+n.to_bytes(2,'big') if n>255 else bytes([129,n]))+data
    def integer(data):
        data=data.lstrip(b'\x00') or b'\x00'
        return der(2,(b'\x00' if data[0]>127 else b'')+data)
    key=der(48,integer(b'')+b''.join(integer(base64.b64decode(i)) for i in lines[1:]))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.NamedTemporaryFile(dir='.',delete_on_close=False) as tmp:
        p=Path(tmp.name)
        tmp.close()
        p.write_bytes(b'-----BEGIN CERTIFICATE-----\n'+lines[0]+b'\n-----END CERTIFICATE-----\n-----BEGIN RSA PRIVATE KEY-----\n'+base64.encodebytes(key)+b'-----END RSA PRIVATE KEY-----\n')
        ctx.load_cert_chain(p)
    return ctx

class LocalServer(ThreadingHTTPServer):
    # Windows can otherwise route requests to a second, older counter on
    # the same address. Let the launcher's free-port fallback handle conflicts.
    allow_reuse_address=False
    allow_reuse_port=False

    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

    def __init__(self,address,handler):
        self.capacity=threading.BoundedSemaphore(12)
        super().__init__(address,handler)

    def process_request(self,request,address):
        request.settimeout(12)
        if not self.capacity.acquire(blocking=False):
            request.close()
            return
        try:super().process_request(request,address)
        except Exception:
            self.capacity.release()
            raise

    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.capacity.release()


def frame_data(raw):
    if not raw.startswith(b'\xff\xd8'):raise ValueError('Expected a JPEG image')
    img=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_COLOR)
    if img is None or max(img.shape[:2])>1280:raise ValueError('Invalid image size')
    return img


class LocalHTTP(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    disable_nagle_algorithm=True
    def log_message(self,*args): pass
    def browser_cookie(self):
        self.send_header('Set-Cookie',f'counter_{self.server.server_port}={browser_session}; HttpOnly; SameSite=Strict; Path=/')
    def reply(self,data,kind='application/json',status=200,headers=None):
        if not isinstance(data,bytes): data=json.dumps(data).encode()
        self.send_response(status)
        # Only reuse connections for successful, fully consumed stream requests.
        if (status!=200 or self.close_connection or self.headers.get('Transfer-Encoding')
                or (self.command=='GET' and self.headers.get('Content-Length'))
                or not self.path.startswith(('/send/','/frame/','/detect/','/custom/','/world/',
                                             '/codes','/stream-ready','/camera-state','/camera-preview/'))):
            self.send_header('Connection','close')
        for name,value in (headers or {}).items():self.send_header(name,str(value))
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        if status==200 and self.path=='/config' and self.local_browser():
            self.browser_cookie()
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Permissions-Policy','camera=(self), microphone=(), geolocation=()')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def pc_origin(self):
        return (not isinstance(self.connection,ssl.SSLSocket)
                and self.client_address[0]=='127.0.0.1'
                and self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}')
    def local_browser(self):
        return (self.pc_origin()
                and self.headers.get('Sec-Fetch-Site')=='same-origin'
                and self.headers.get('X-Counter-App')=='controller')
    def authorized(self):
        key=phone_key if isinstance(self.connection,ssl.SSLSocket) else token
        if secrets.compare_digest(self.headers.get('X-Key','').encode(),key.encode()):
            return True
        if not self.local_browser():return False
        expected=f'counter_{self.server.server_port}={browser_session}'.encode()
        return any(secrets.compare_digest(part.strip().encode(),expected)
                   for part in self.headers.get('Cookie','').split(';'))
    def phone_request(self):
        return isinstance(self.connection,ssl.SSLSocket)


class Routes:
    """Shared endpoints. The transport supplies authentication and responses."""
    cloud_host=False

    def do_GET(self):
        global launch_ticket,receiver_until
        if self.path.startswith('/open/'):
            with launch_lock:
                valid=(self.pc_origin() and launch_ticket and time.monotonic()<launch_deadline
                       and secrets.compare_digest(self.path[6:].encode(),launch_ticket.encode()))
                if valid:launch_ticket=None
            self.send_response(303)
            self.send_header('Connection','close')
            if valid:self.browser_cookie()
            self.send_header('Location','/#'+token if valid else '/')
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Length','0')
            self.end_headers()
            return
        if self.path=='/stream-ready':
            with transport:
                paired_sender=(self.phone_request() and camera.get('paired')
                               and self.headers.get('X-Key')==camera.get('sender'))
                if not paired_sender and not self.authorized():return self.reply({},status=403)
                if paired_sender:camera['seen']=time.monotonic()
                def has_room():return len(pending)<2 or time.monotonic()>=receiver_until
                if self.headers.get('X-Wait')=='1':transport.wait_for(has_room,timeout=.3)
                ready=has_room()
            return self.reply(dict(ready=ready))
        if self.path=='/camera-state' and self.phone_request():
            with transport:
                if stopping.is_set():return self.reply({},status=403)
                if not camera.get('sender') or self.headers.get('X-Key')!=camera['sender']:
                    return self.reply({},status=403)
                if not camera.get('paired') and time.monotonic()>camera['expires']:
                    return self.reply({},status=403)
                alerts=[item for at,item in camera.get('alerts',[]) if time.monotonic()-at<45]
                details=self.headers.get('X-Preview')=='1' and camera.get('paired')
                camera['details_until']=time.monotonic()+2 if details else 0
                if not details:camera.pop('preview',None)
                preview=camera.get('preview')
                if preview and time.monotonic()-preview[0]>4:preview=None
                state=dict(paired=camera.get('paired',False),alerts=alerts,
                           preview=preview[1] if preview else None)
            return self.reply(state)
        if self.path=='/client.js':
            parts=[path.read_text(encoding='utf-8-sig') for path in CLIENT_SCRIPTS]
            script='(function(){\n'+'\n;\n'.join(parts)+'\n})();'
            return self.reply(script.encode('utf-8'),'text/javascript; charset=utf-8')
        if self.path in WEB_FILES:
            file,kind=WEB_FILES[self.path]
            return self.reply(file.read_bytes(),kind+'; charset=utf-8')
        if not self.authorized(): return self.reply({},status=403)
        if self.path=='/lifecycle':return self.reply(dict(stopping=stopping.is_set()))
        if self.path in ('/camera-qr','/camera-status') and mobile and not self.phone_request():
            with transport:
                if self.path=='/camera-status':
                    return self.reply(dict(paired=camera.get('paired',False),sequence=latest[0],live=time.monotonic()-camera.get('seen',-10)<4))
                if 'invite' not in camera:return self.reply({},status=400)
                qr=cv.QRCodeEncoder_create().encode(camera_link())
            return self.reply(cv.imencode('.png',cv.resize(qr,None,fx=8,fy=8,interpolation=cv.INTER_NEAREST))[1].tobytes(),'image/png')
        if self.path=='/sample':return self.reply(sample())
        if self.path=='/backup' and self.pc_origin():
            return self.reply(db.backup())
        if self.path=='/daily':
            daily_summary(db)
            return self.reply(db.read('daily'))
        if self.path=='/runs':
            return self.reply(db.run_summaries())
        if self.path.startswith('/run/'):
            return self.reply(db.run_by_id(self.path[5:]))
        if self.path=='/config': return self.reply(dict(names=names,mobile=mobile,cloudHost=self.cloud_host,cameraVersion=2,smartMissing=smart.missing(),defaults=db.setting("defaults"),schedule=db.setting("schedule"),profiles=db.read('profiles'),stations=db.read('stations'),sessions=db.read('sessions')))
        if self.path=='/latest':
            seq,data=latest
            return self.reply(dict(seq=seq,image=base64.b64encode(data).decode()))
        if self.path=='/qr' and mobile:
            qr=cv.QRCodeEncoder_create().encode(mobile)
            return self.reply(cv.imencode('.png',cv.resize(qr,None,fx=8,fy=8,interpolation=cv.INTER_NEAREST))[1].tobytes(),'image/png')
        if self.path.startswith('/frame/'):
            if not re.fullmatch(r"/frame/[0-9]{1,18}",self.path):return self.reply({},status=400)
            binary=self.headers.get('Accept')=='image/jpeg'
            with transport:
                ack=int(self.path.split('/')[-1]) if self.path.split('/')[-1].isdigit() else 0
                if pending and pending[0][0]==ack:
                    pending.pop(0)
                    transport.notify_all()
                receiver_until=time.monotonic()+12
                if binary and not pending:transport.wait_for(lambda:bool(pending),timeout=.35)
                seq,data=pending[0][:2] if pending else (ack,b'')
                depth=len(pending)
                details=camera.get('details_until',0)>time.monotonic()
            if binary:
                return self.reply(data,'image/jpeg',headers={'X-Sequence':seq,'X-Depth':depth,'X-Details':int(details)})
            return self.reply(dict(seq=seq,image=base64.b64encode(data).decode(),depth=depth,details=details))
        return self.reply({},status=404)
    def do_POST(self):
        global latest,receiver_until,phone_key,mobile
        secure=self.phone_request()
        credential=self.headers.get('X-Key','')
        if secure and self.path=='/camera-join':
            if stopping.is_set():return self.reply({},status=403)
            # A retry from the same camera tab can recover a lost response.
            length=self.headers.get('Content-Length','')
            if length not in ('1','32'):return self.reply({},status=400)
            client=self.rfile.read(int(length))
            if not re.fullmatch(b'1|[a-f0-9]{32}',client):return self.reply({},status=400)
            with transport:
                if (len(client)==32 and client==camera.get('client') and credential==camera.get('used')
                        and (camera.get('paired') or time.monotonic()<=camera['expires'])):
                    return self.reply(dict(code=camera.get('code',''),sender=camera['sender']))
                if not credential or credential!=camera.get('invite') or time.monotonic()>camera['expires']:
                    return self.reply({},status=403)
                camera.update(used=camera.pop('invite'),client=client)
                camera.update(sender=secrets.token_urlsafe(24),code=f'{secrets.randbelow(10000):04d}')
                return self.reply(dict(code=camera['code'],sender=camera['sender']))
        sender=secure and self.path.startswith('/send/') and credential and credential==camera.get('sender')
        if not sender and not self.authorized(): return self.reply({},status=403)
        try:
            size=int(self.headers['Content-Length'])
            limit=128*1024*1024 if self.path=='/restore' and self.pc_origin() else 16000000 if self.path=='/xlsx' else 3000000
            if not 0<size<=limit: raise ValueError('File too large')
            raw=self.rfile.read(size)
            if self.path.startswith('/camera-preview/') and not secure:
                _,_,listener,count,target=self.path.split('/')
                if not re.fullmatch(r'\d{1,15}',count) or not re.fullmatch(r'\d{1,15}',target):
                    raise ValueError('Invalid preview count')
                frame_data(raw)
                preview=dict(count=int(count),target=int(target),image=base64.b64encode(raw).decode())
                with transport:
                    accepted=(camera.get('paired') and listener==camera.get('listener')
                              and camera.get('details_until',0)>time.monotonic())
                    if accepted:camera['preview']=(time.monotonic(),preview)
                return self.reply(bool(accepted))
            if self.path=='/camera-alert' and not secure:
                item=json.loads(raw)
                if (not isinstance(item,dict) or not isinstance(item.get('message'),str)
                        or not 0<len(item['message'])<=400 or item.get('level') not in ('goal','warning','urgent')
                        or not re.fullmatch('[0-9a-f]{32}',str(item.get('id','')))):
                    raise ValueError('Invalid camera alert')
                with transport:
                    if not camera.get('paired') or not camera.get('listener') or item.get('listener')!=camera['listener']:
                        return self.reply(False)
                    notice={k:item[k] for k in ('message','level','id')}
                    camera['alerts']=(camera.get('alerts',[])+[(time.monotonic(),notice)])[-12:]
                return self.reply(True)
            if self.path=='/preferences' and self.pc_origin():
                obj=json.loads(raw)
                if obj.get('id')=='schedule':
                    previous=db.setting('schedule')
                    obj['since']=previous['since'] if previous.get('enabled') else (date.today()-timedelta(days=1)).isoformat()
                db.put('settings',obj)
                return self.reply(True)
            if self.path=='/restore' and self.pc_origin():
                result=db.restore(json.loads(raw))
                profile_cache.clear()
                return self.reply(result)
            if self.path=='/xlsx':
                return self.reply(workbook(json.loads(raw)),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            if not secure and mobile and self.path in ('/camera-invite','/camera-pair','/camera-end'):
                with transport:
                    if self.path=='/camera-pair':
                        if camera.get('paired') and raw==camera.get('accepted'):
                            return self.reply(True)
                        if not camera.get('code') or time.monotonic()>camera['expires'] or raw!=camera['code'].encode():
                            raise ValueError('Check the code on the camera or request a new QR.')
                        camera.pop('code')
                        camera['accepted']=raw
                        camera['paired']=True
                        latest=(latest[0]+1,b'')
                        return self.reply(True)
                    if self.path=='/camera-invite' and camera.get('paired'):
                        raise ValueError('A camera is already paired. Refresh this page to reconnect.')
                    if camera.get('paired'):
                        latest=(latest[0]+1,b'')
                        pending.clear()
                        receiver_until=0
                    camera.clear()
                    if self.path=='/camera-invite':
                        camera.update(invite=secrets.token_urlsafe(24),expires=time.monotonic()+300)
                        return self.reply(dict(link=camera_link()))
                    return self.reply(True)
            if self.path=='/unpair' and mobile and not secure:
                with transport:
                    camera.clear()
                    phone_key=secrets.token_urlsafe(20)
                    mobile=mobile.split('#')[0]+'#'+phone_key
                    latest=(latest[0]+1,b'')
                    pending.clear()
                    receiver_until=0
                return self.reply(True)
            if self.path in ('/profiles','/stations','/sessions','/runs'):
                item=json.loads(raw)
                saved=db.put(self.path[1:],item)
                if self.path=='/profiles':profile_cache.pop(item['id'],None)
                return self.reply(saved)
            if self.path in ('/listen','/leave'):
                with transport:
                    camera.pop('preview',None)
                    if self.path=='/listen' and not secure and camera.get('paired'):
                        camera['listener']=raw.decode() if re.fullmatch(b'[0-9a-f]{32}',raw) else None
                        camera['alerts']=[]
                    elif self.path=='/leave':
                        camera.pop('listener',None)
                    pending.clear()
                    receiver_until=time.monotonic()+12 if self.path=='/listen' else 0
                return self.reply(latest[0])
            if self.path.startswith('/send/'):
                if stopping.is_set():return self.reply({},status=403)
                ident=self.path.split('/')[-1]
                if not re.fullmatch('[a-zA-Z0-9-]{1,64}',ident):raise ValueError('Invalid frame ID')
                decoded=frame_data(raw)
                with transport:
                    if sender and (not camera.get('paired') or credential!=camera.get('sender')):
                        return self.reply({},status=403)
                    if camera.get('paired') and not sender:
                        return self.reply(dict(error='Disconnect the active camera first.'),status=409)
                    if sender:camera['seen']=time.monotonic()
                    if ident not in received:
                        capacity=2 if ident.startswith('live-') else 32
                        if time.monotonic()<receiver_until and len(pending)>=capacity:
                            return self.reply(dict(retry=True))
                        latest=(latest[0]+1,raw)
                        if time.monotonic()<receiver_until:
                            pending.append((*latest,decoded if ident.startswith('live-') else None,{}))
                            transport.notify_all()
                        received[ident]=True
                        if len(received)>512:received.pop(next(iter(received)))
                    depth=len(pending)
                return self.reply(dict(depth=depth))
            # The controller can reuse the current unacknowledged frame for
            # every detector. Never substitute another frame on a stale ID.
            prediction_cache=None
            def input_frame():
                nonlocal prediction_cache
                if not raw.startswith(b'frame:'):return frame_data(raw)
                seq=int(raw[6:])
                with transport:
                    if not pending or pending[0][0]!=seq:raise ValueError('Frame expired. Reconnect the camera.')
                    _,jpeg,decoded,prediction_cache=pending[0]
                return decoded if decoded is not None else frame_data(jpeg)
            if self.path.startswith('/world/'):
                _,_,threshold,words=self.path.split('/',3)
                image=input_frame()
                try:
                    groups=smart.detect(image,unquote(words),float(threshold))
                except ValueError:raise
                except Exception:
                    logging.exception('YOLO-World inference failed')
                    raise ValueError('Smart Mode failed. Run SmartSetup.cmd and check counter.log.')
                return self.reply(groups)
            if self.path=='/codes':
                frame=input_frame()
                result=[]
                ok,values,_,_=cv.QRCodeDetector().detectAndDecodeMulti(frame)
                if ok:result.extend('QR '+v[:120] for v in values if v)
                if hasattr(cv,'barcode_BarcodeDetector'):
                    reader=cv.barcode_BarcodeDetector()
                    for scale in (1,.67,.5,.4,.333):
                        sample_frame=frame if scale==1 else cv.resize(frame,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
                        if min(sample_frame.shape[:2])<48:break
                        ok,values,kinds,_=reader.detectAndDecodeWithType(sample_frame)
                        if ok:
                            result.extend(k+' '+v for k,v in zip(kinds,values) if v)
                            break
                return self.reply(result)
            if self.path=='/preview':
                obj=json.loads(raw)
                if not .2<=float(obj['conf'])<=.95:raise ValueError('Invalid confidence')
                frame=frame_data(base64.b64decode(obj['image'].split(',')[1]))
                return self.reply(match(frame,decode_refs(obj['refs']),float(obj['conf'])))
            _,action,cat,conf=self.path.split('/')
            if action not in ('detect','custom') or not .2<=float(conf)<=.95: raise ValueError()
            frame=input_frame()
            if action=='custom':
                if cat not in profile_cache:
                    profile=next((p for p in db.read('profiles') if p['id']==cat),None)
                    if not profile: raise ValueError('Refresh the profile list')
                    profile_cache[cat]=prepare_profile(profile)
                return self.reply(match_profile(frame,profile_cache[cat],float(conf)))
            if not 0<=int(cat)<len(names): raise ValueError()
            return self.reply(detect(frame,int(cat),float(conf),prediction_cache))
        except sqlite3.Error:
            logging.exception('Storage operation failed')
            return self.reply(dict(error='Storage unavailable. Check disk space and retry.'),status=503)
        except (ValueError,TypeError,cv.error,KeyError,IndexError,AttributeError,OverflowError) as exc:
            msg=str(exc) if isinstance(exc,ValueError) else 'Invalid frame or settings.'
            return self.reply(dict(error=msg[:150]),status=400)

class Handler(Routes,LocalHTTP):
    """Local Windows dashboard and private-network camera server."""


def open_dashboard(base):
    global launch_ticket,launch_deadline
    while True:
        with launch_lock:
            launch_ticket=secrets.token_urlsafe(32)
            launch_deadline=time.monotonic()+120
            url=base+'open/'+launch_ticket
        try:
            if not webbrowser.open(url):print('Open the private PC link above in your browser.')
        except (OSError,webbrowser.Error):
            print('Browser unavailable. Open the private PC link above.')
        if not sys.stdin or not sys.stdin.isatty():return
        print('Press Enter to reopen this dashboard. Ctrl+C stops the server.',flush=True)
        if os.name=='nt':
            import msvcrt
            while not stopping.wait(.15):
                if msvcrt.kbhit() and msvcrt.getwch()=='\r':break
            if stopping.is_set():return
        else:
            try:input()
            except (EOFError,OSError):return

if __name__=='__main__':
    try:
        server=LocalServer(('127.0.0.1',8787),Handler)
    except OSError:
        server=LocalServer(('127.0.0.1',0),Handler)
    if '--mobile' in sys.argv:
        try:
            candidates=socket.gethostbyname_ex(socket.gethostname())[2]
            networks=[ipaddress.ip_network(n) for n in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')]
            ip=next((v for v in candidates if any(ipaddress.ip_address(v) in n for n in networks)),None)
            if not ip:raise ValueError('Connect to a private Wi-Fi network and restart Phone.cmd.')
            ctx=tls(ip)
            try:remote=LocalServer((ip,8788),Handler)
            except OSError:remote=LocalServer((ip,0),Handler)
            remote.socket=ctx.wrap_socket(remote.socket,server_side=True,do_handshake_on_connect=False)
            threading.Thread(target=remote.serve_forever,daemon=True).start()
            mobile=f'https://{ip}:{remote.server_port}/#{phone_key}'
        except Exception as e: print('Phone service unavailable',e)
    base=f'http://127.0.0.1:{server.server_port}/'
    print(f'PC counter ready on port {server.server_port}. Keep this window open.',flush=True)
    print('Phone service:', 'ready' if mobile else 'unavailable',flush=True)
    print('Private PC link for this run (copy the entire line if needed):',flush=True)
    print(base+'#'+token,flush=True)
    if '--test' not in sys.argv:
        threading.Thread(target=open_dashboard,args=(base,),daemon=True).start()
    owner=globals().get('instance')
    if owner:
        def watch_restart():
            while not owner.restarting():time.sleep(.2)
            print('Restart requested. Saving browser checkpoints...',flush=True)
            stopping.set()
            time.sleep(4)
            server.shutdown()
        threading.Thread(target=watch_restart,daemon=True).start()
    threading.Thread(target=report_worker,args=(db,stopping),daemon=True).start()
    try:server.serve_forever()
    finally:
        server.server_close()
        if mobile:
            remote.shutdown()
            remote.server_close()

