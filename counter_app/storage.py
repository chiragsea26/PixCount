import base64
from datetime import datetime
import json
import os
import re
import sqlite3
import threading
import cv2 as cv
import numpy as np

from .paths import ROOT


def open_store():
    """Use the same database for the desktop and phone launchers."""
    return Store(os.getenv('COUNTER_DB', str(ROOT / 'counter.sqlite3')))


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute('PRAGMA busy_timeout=8000')
        self.db.execute('CREATE TABLE IF NOT EXISTS items(kind TEXT,id TEXT,data TEXT,PRIMARY KEY(kind,id))')

    def read(self, kind):
        with self.lock:
            return [json.loads(row[0]) for row in self.db.execute(
                'SELECT data FROM items WHERE kind=? ORDER BY rowid DESC',(kind,))]

    def run_summaries(self):
        with self.lock:
            rows=self.db.execute("""SELECT json_remove(data,'$.events','$.trackState','$.corrections')
                FROM items WHERE kind='runs' ORDER BY rowid DESC""")
            return [json.loads(row[0]) for row in rows]

    def run_by_id(self,ident):
        with self.lock:
            row=self.db.execute("SELECT data FROM items WHERE kind='runs' AND id=?",(ident,)).fetchone()
            return json.loads(row[0]) if row else None

    def setting(self,ident):
        with self.lock:
            row=self.db.execute("SELECT data FROM items WHERE kind='settings' AND id=?",(ident,)).fetchone()
            return json.loads(row[0]) if row else {}

    def backup(self):
        with self.lock:
            data={k:[] for k in ('profiles','stations','sessions','runs','settings')}
            for kind,raw in self.db.execute("SELECT kind,data FROM items ORDER BY rowid"):
                if kind in data:data[kind].append(json.loads(raw))
        return dict(format='counter-v1',items=data)

    def restore(self,backup):
        if not isinstance(backup,dict) or backup.get('format')!='counter-v1':
            raise ValueError('Select a Pix Count backup')
        data=backup['items']
        temp=Store(':memory:')
        try:
            for kind in ('profiles','stations','sessions','runs','settings'):
                if kind=='settings' and kind not in data:continue
                if not isinstance(data[kind],list):raise ValueError('Incomplete backup')
                for row in data[kind]:temp.put(kind,row)
            added=skipped=0
            with self.lock,self.db:
                self.db.execute('BEGIN IMMEDIATE')
                names={(kind,json.loads(raw)['name'].casefold()) for kind,raw in self.db.execute(
                    "SELECT kind,data FROM items WHERE kind IN ('profiles','stations')")}
                for kind,ident,raw in temp.db.execute('SELECT kind,id,data FROM items ORDER BY rowid'):
                    if kind in ('profiles','stations') and (kind,json.loads(raw)['name'].casefold()) in names:
                        skipped+=1
                        continue
                    cursor=self.db.execute('INSERT OR IGNORE INTO items VALUES(?,?,?)',(kind,ident,raw))
                    added+=cursor.rowcount
                    skipped+=1-cursor.rowcount
            return dict(added=added,skipped=skipped)
        finally:temp.db.close()

    def put(self, kind, item):
        if kind=='settings':
            ident=item['id']
            if ident=='schedule':
                if type(item['enabled'])!=bool or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',item['time']):
                    raise ValueError('Choose a valid daily report time')
                datetime.strptime(item['since'],'%Y-%m-%d')
            elif ident=='defaults':
                if len(json.dumps(item))>12000:raise ValueError('Too many settings')
                for field,limit in [('target',999999),('idleSeconds',86400),('motionSeconds',86400),('warnScore',100),('conf',95)]:
                    value=item.get(field,'')
                    if value!='' and (not str(value).isdecimal() or not 0<=int(value)<=limit):
                        raise ValueError('Invalid '+field)
                for field in ('extraLines','extraProducts'):
                    if not isinstance(item.get(field),list) or not all(isinstance(x,str) for x in item[field]):
                        raise ValueError('Invalid selection')
                if not all(isinstance(item.get(k,''),str) for k in ('restricted','language','shift','operator')):
                    raise ValueError('Invalid settings')
                if not all(type(item.get(k,False))==bool for k in ('snapshots','sound','scanCodes')):
                    raise ValueError('Invalid alert preferences')
            else:raise ValueError('Unknown settings')
        elif kind=='runs':
            ident=item['id']
            if len(json.dumps(item))>2200000 or not isinstance(item.get('counts'),list):
                raise ValueError('Invalid run data')
            if not isinstance(item.get('options'),dict) or not all(isinstance(item['options'].get(k),list) for k in ('lines','products')):
                raise ValueError('Invalid run options')
            if not all(isinstance(c,dict) and type(c.get('n'))==int and isinstance(c.get('name'),str) for c in item['counts']):
                raise ValueError('Invalid station breakdown')
            if not all(isinstance(item.get(k),str) for k in ('label','station','object','updated','started')):
                raise ValueError('Invalid run details')
            if type(item.get('total'))!=int or type(item.get('offset'))!=int:
                raise ValueError('Invalid checkpoint')
            if not isinstance(item.get('events'),list) or len(item['events'])>100:
                raise ValueError('Invalid event history')
            for event in item['events']:
                if not isinstance(event.get('message'),str) or not isinstance(event.get('time'),str):
                    raise ValueError('Invalid event')
                if event.get('image') and not re.fullmatch('data:image/jpeg;base64,[a-zA-Z0-9+/=]+',event['image']):
                    raise ValueError('Invalid event image')
        elif kind == 'sessions':
            if not isinstance(item,list) or len(item) not in (15,17) or not all(isinstance(v,(int,str)) for v in item):
                raise ValueError('Invalid session')
            ident = item[14]
            if len(item)==17:
                raw,truth=item[15:17]
                if type(raw)!=int or raw<0 or (truth!='' and (type(truth)!=int or not 0<=truth<=999999999)):
                    raise ValueError('Invalid verification count')
                if type(item[9])!=int or max(0,raw+item[9])!=item[8]:
                    raise ValueError('Inconsistent count')
            if type(item[8])!=int or item[8]<0 or type(item[9])!=int:
                raise ValueError('Invalid count')
            if any(len(str(x))>512 for i,x in enumerate(item) if i!=13) or len(str(item[13]))>64000:
                raise ValueError('Report fields too long')
            for v in item[:2]:datetime.fromisoformat(v)
        else:
            if not isinstance(item,dict):raise ValueError('Invalid profile')
            ident = item['id']
            if not isinstance(item['name'],str) or not 1<=len(item['name'].strip())<=80:
                raise ValueError('Enter a name with up to 80 characters')
            if kind == 'profiles':
                if not isinstance(item['refs'],list) or not 1<=len(item['refs'])<=6:
                    raise ValueError('Choose up to six references')
                if type(item.get('conf')) not in (float,int) or not 20<=item['conf']<=95:
                    raise ValueError('Invalid match threshold')
                if item.get('angles',0) not in (0,90,30,15) or type(item.get('dense',False))!=bool:
                    raise ValueError('Invalid package options')
                prepare_profile(item)
            elif kind == 'stations':
                if type(item['direction'])!=int or type(item['mode'])!=int or type(item.get('entries',False))!=bool:
                    raise ValueError('Invalid station')
                if item['mode'] not in (0,1) or item['direction'] not in range(5) or not 5<=int(item['line'])<=100:
                    raise ValueError('Invalid station settings')
                if 'region' in item:
                    r=item['region']
                    if not isinstance(r,list) or len(r)!=4 or not all(type(n) in (float,int) and 0<=n<=1 for n in r):
                        raise ValueError('Invalid coordinates')
                    dx,dy=abs(r[2]-r[0]),abs(r[3]-r[1])
                    if (max(dx,dy) if item['mode'] else min(dx,dy))<0.02:
                        raise ValueError('Draw a larger region')
            else:
                raise ValueError('Unknown collection')
        if not re.fullmatch('[a-zA-Z0-9-]{1,60}',ident):
            raise ValueError('Invalid ID')
        with self.lock, self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if kind=='sessions':
                saved=self.db.execute('SELECT data FROM items WHERE kind=? AND id=?',(kind,ident)).fetchone()
                if saved:
                    if json.loads(saved[0])==item:return True
                    raise ValueError('This session ID already has a saved result.')
            elif kind not in ('runs','settings'):
                for key,data in self.db.execute('SELECT id,data FROM items WHERE kind=?',(kind,)):
                    if key!=ident and json.loads(data)['name'].casefold()==item['name'].casefold():
                        raise ValueError('That name is already in use')
            self.db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?)',(kind,ident,json.dumps(item)))
        return True


def decode_refs(refs):
    if not isinstance(refs,list) or not 1<=len(refs)<=6:raise ValueError('Invalid references')
    images=[]
    for data in refs:
        if not isinstance(data,str) or not data.startswith('data:image/jpeg;base64,'):
            raise ValueError('Use JPEG references')
        image=cv.imdecode(np.frombuffer(base64.b64decode(data.split(',')[1]),np.uint8),cv.IMREAD_COLOR)
        if image is None or min(image.shape[:2])<12 or max(image.shape[:2])>450 or cv.cvtColor(image,cv.COLOR_BGR2GRAY).std()<5:
            raise ValueError('Include the outline and some contrasting background')
        images.append(image)
    return images


def rotate_crop(image,angle):
    if angle%90==0:return np.ascontiguousarray(np.rot90(image,angle//90))
    h,w=image.shape[:2]
    matrix=cv.getRotationMatrix2D((w/2,h/2),angle,1)
    size=np.ceil(np.abs(matrix[:,:2])@np.array([w,h])).astype(int)
    matrix[:,2]+= (size-[w,h])/2
    return cv.warpAffine(image,matrix,tuple(size),borderMode=cv.BORDER_REPLICATE)


def features(image):
    # Preserve layout as well as packaging color. Resizing normalizes crop size.
    small=cv.resize(image,(16,16),interpolation=cv.INTER_AREA)
    return small.astype(np.float32).reshape(-1)/255


def prepare_profile(profile):
    positive=decode_refs(profile['refs'])
    step=profile.get('angles') or 360
    templates=[rotate_crop(r,a) for a in range(0,360,step) for r in positive]
    model=None
    if profile.get('negative'):
        negative=decode_refs(profile['negative'])
        samples=[]; labels=[]
        for label,items in ((1,templates),(-1,[rotate_crop(r,a) for a in range(0,360,step) for r in negative])):
            for image in items:
                for scale in (.87,1.,1.13):
                    samples.append(features(cv.convertScaleAbs(image,alpha=scale)))
                    labels.append(label)
        model=cv.ml.SVM_create()
        model.setType(cv.ml.SVM_C_SVC)
        model.setKernel(cv.ml.SVM_LINEAR)
        model.setC(2)
        x=np.array(samples,np.float32)
        model.train(x,cv.ml.ROW_SAMPLE,np.array(labels,np.int32))
        if len(set(model.predict(x)[1].ravel()))<2:
            raise ValueError('Choose more distinct positive and negative examples.')
    return templates,model,profile.get('dense',False),len(positive)


def match_profile(frame,prepared,threshold):
    refs,model,dense,originals=prepared
    return match(frame,refs,threshold,model,dense,originals)


def match(frame, refs, threshold,model=None,dense=False,originals=None):
    boxes,scores=[],[]
    gray=None
    for index,ref in enumerate(refs):
        # Neutral templates need only one channel; preserve color for colored products.
        base=frame
        if cv.absdiff(ref[:,:,0],ref[:,:,1]).max()<=4 and cv.absdiff(ref[:,:,2],ref[:,:,1]).max()<=4:
            if gray is None:gray=cv.cvtColor(frame,cv.COLOR_BGR2GRAY)
            base=gray
            ref=cv.cvtColor(ref,cv.COLOR_BGR2GRAY)
        # Search a wider size range for custom objects. Keep the original crop for an exact match.
        scales=(.70,.85,1,1.15,1.30,1.45)
        if originals and index>=originals:scales=(1,)
        for scale in scales:
            if min(ref.shape[:2])*scale<10:continue
            tile=ref if scale==1 else cv.resize(ref,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA if scale<1 else cv.INTER_LINEAR)
            h,w=tile.shape[:2]
            if h>frame.shape[0] or w>frame.shape[1]:
                continue
            result=cv.matchTemplate(base,tile,cv.TM_CCOEFF_NORMED)
            peaks=cv.dilate(result,np.ones((9,9),np.uint8))
            ys,xs=np.where((result>=threshold)&(result==peaks))
            for i in np.argsort(result[ys,xs])[-250:]:
                x,y=int(xs[i]),int(ys[i])
                boxes.append([x,y,w,h])
                scores.append(float(result[y,x]))
    if model is not None and boxes:
        inputs=np.array([features(frame[y:y+h,x:x+w]) for x,y,w,h in boxes])
        accept=model.predict(inputs)[1].ravel()>0
        boxes=[b for b,ok in zip(boxes,accept) if ok]
        scores=[s for s,ok in zip(scores,accept) if ok]
    keep=cv.dnn.NMSBoxes(boxes,scores,threshold,.55 if dense else .28)
    result=[]
    for i in keep:
        x,y,w,h=boxes[i]
        if dense and any(abs(x+w/2-u-a/2)<min(w,a)*.23 and abs(y+h/2-v-b/2)<min(h,b)*.23 for u,v,a,b,_ in result):
            continue
        result.append([x,y,w,h,round(scores[i],2)])
    return result

