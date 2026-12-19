"""Optional CPU-capable YOLO-World inference, loaded only for Smart Mode."""
from importlib.util import find_spec
import os
import sys
import threading

from .paths import ROOT, MODELS
WEIGHTS=MODELS/'yolov8s-worldv2.pt'
TEXT=MODELS/'clip'/'ViT-B-32.pt'
PACKAGES=ROOT/'.smart-packages'
URL='https://github.com/ultralytics/assets/releases/download/v8.4.0/'+WEIGHTS.name
_lock=threading.Lock()
_model=None
_classes=None


def missing():
    if PACKAGES.is_dir() and str(PACKAGES) not in sys.path:
        sys.path.insert(0,str(PACKAGES))
    absent=[name for name in ('torch','torchvision','ultralytics','clip','ftfy','regex') if find_spec(name) is None]
    return absent+[p.name for p in (WEIGHTS,TEXT) if not p.is_file() or not p.stat().st_size]


def prompts(text):
    if not isinstance(text,str) or len(text)>360:raise ValueError('Enter up to 360 characters.')
    words=list(dict.fromkeys(' '.join(item.split()).lower() for item in text.split(',') if item.strip()))
    if not 1<=len(words)<=8 or any(len(word)>64 for word in words):
        raise ValueError('Enter 1 to 8 comma-separated object names, up to 64 characters each.')
    return words


def detect(frame,text,confidence):
    global _model,_classes
    labels=prompts(text)
    if not .2<=confidence<=.95:raise ValueError('Choose a confidence from 20 to 95%.')
    with _lock:
        if _model is None:
            unavailable=missing()
            if unavailable:raise ValueError('Run SmartSetup.cmd on the PC. Missing '+', '.join(unavailable))
            os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'Ultralytics'))
            os.environ['YOLO_AUTOINSTALL']='false'
            os.environ['YOLO_OFFLINE']='true'
            from ultralytics import YOLOWorld
            from ultralytics.nn import text_model
            text_model.WEIGHTS_DIR=MODELS
            _model=YOLOWorld(str(WEIGHTS))
        if _classes!=labels:
            _classes=None
            _model.set_classes(labels.copy())
            _classes=labels
        result=_model.predict(source=frame,imgsz=640,conf=confidence,verbose=False,save=False)[0]
        groups=[[] for _ in labels]
        for x,y,u,v,score,index in result.boxes.data.cpu().tolist():
            groups[int(index)].append([round(x),round(y),round(u-x),round(v-y),round(score,3)])
        return groups


def setup():
    import subprocess
    from urllib.request import urlopen
    import shutil
    import numpy as np
    MODELS.mkdir(exist_ok=True)
    if not WEIGHTS.exists():
        print('Downloading YOLOv8s-Worldv2 from Ultralytics...')
        temp=WEIGHTS.with_suffix('.part')
        try:
            with urlopen(URL,timeout=60) as response,temp.open('wb') as dest:
                shutil.copyfileobj(response,dest)
            if temp.stat().st_size<1000000:raise ValueError('Incomplete model download')
            temp.replace(WEIGHTS)
        finally:temp.unlink(missing_ok=True)
    missing()
    deps=[]
    if find_spec('ultralytics') is None:
        subprocess.run([sys.executable,'-m','pip','install','--target',str(PACKAGES),'ultralytics>=8.4,<9'],check=True)
        sys.path.insert(0,str(PACKAGES))
    if find_spec('clip') is None:deps.append('https://github.com/ultralytics/CLIP/archive/refs/heads/main.zip')
    if deps:
        subprocess.run([sys.executable,'-m','pip','install','--target',str(PACKAGES),'--no-deps',*deps],check=True)
        sys.path.insert(0,str(PACKAGES))
    extras=[m for m in ('ftfy','regex','tqdm','torch','torchvision') if find_spec(m) is None]
    if extras:subprocess.run([sys.executable,'-m','pip','install','--target',str(PACKAGES),*extras],check=True)
    import clip
    print('Preparing CLIP ViT-B/32...')
    clip.load('ViT-B/32',device='cpu',download_root=str(TEXT.parent))
    print('Checking prompt encoding and inference...')
    detect(np.zeros((320,480,3),np.uint8),'cardboard box, plastic bottle',.25)
    print('Smart Mode ready. Restart the counter.')


if __name__=='__main__':
    try:setup()
    except Exception as error:
        print('Smart setup incomplete.',error)
        sys.exit(1)
