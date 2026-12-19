"""Built-in object detection and sample data shared by both interfaces."""
import base64
import threading

import cv2 as cv
import numpy as np

from .paths import MODELS

names = (MODELS / 'coco.names').read_text().splitlines()
net = cv.dnn.readNetFromDarknet(str(MODELS / 'yolov4-tiny.cfg'),str(MODELS / 'yolov4-tiny.weights'))
lock = threading.Lock()


def detect(frame, category, confidence, cache=None):
    h,w = frame.shape[:2]
    side = max(w,h)
    x,y = (side-w)//2,(side-h)//2
    rows=cache.get('rows') if cache is not None else None
    if rows is None:
        square = cv.copyMakeBorder(frame,y,side-h-y,x,side-w-x,cv.BORDER_CONSTANT,value=(114,)*3)
        blob = cv.dnn.blobFromImage(square,1/255,(512,512),swapRB=True)
        with lock:
            net.setInput(blob)
            rows = np.vstack(net.forward(net.getUnconnectedOutLayersNames()))
        if cache is not None:cache['rows']=rows
    boxes,scores = [],[]
    for row in rows[rows[:,5+category] >= confidence]:
        if row[5:].argmax()!=category:
            continue
        a,b,c,d = row[:4]*side
        boxes.append([int(a-c/2)-x,int(b-d/2)-y,int(c),int(d)])
        scores.append(float(row[5+category]))
    return [boxes[i]+[round(scores[i],2)] for i in cv.dnn.NMSBoxes(boxes,scores,confidence,.42)]


def sample():
    img=np.full((380,640,3),229,np.uint8)
    for x in (140,320,500):
        cv.circle(img,(x+4,194),59,(178,183,181),-1,cv.LINE_AA)
        cv.circle(img,(x,190),59,(64,75,72),-1,cv.LINE_AA)
        cv.circle(img,(x,190),55,(126,144,139),-1,cv.LINE_AA)
        cv.circle(img,(x,190),52,(92,103,102),-1,cv.LINE_AA)
        cv.circle(img,(x,190),28,(47,59,54),-1,cv.LINE_AA)
        cv.circle(img,(x,190),23,(229,229,229),-1,cv.LINE_AA)
    def encode(image):return 'data:image/jpeg;base64,'+base64.b64encode(cv.imencode('.jpg',image)[1]).decode()
    return dict(photo=encode(img),refs=[encode(img[120:260,70:210])])
