"""Tracking and finite counting zones for the Windows counter."""
from math import hypot


def inside(p, region):
    x,y,u,v=region
    return min(x,u)<=p[0]<=max(x,u) and min(y,v)<=p[1]<=max(y,v)


def normal(region, direction):
    x,y,u,v=region
    nx,ny=v-y,x-u
    length=hypot(nx,ny) or 1
    scale=(-1 if (nx,-nx,ny,-ny,1)[direction]<0 else 1)/length
    return nx*scale,ny*scale


class Tracker:
    def __init__(self):
        self.tracks=[]
        self.total=0

    def count(self,boxes,region,mode,direction):
        centers=[(x+w/2,y+h/2) for x,y,w,h,_ in boxes]
        visible=[i for i,p in enumerate(centers) if mode==1 or inside(p,region)]
        if mode==0:
            self.total=len(visible)
            return visible
        candidates=[]
        for i,(x,y) in enumerate(centers):
            for j,t in enumerate(self.tracks):
                px,py=t['point']
                vx,vy=t['speed']
                gap=t['miss']+1
                distance=hypot(x-px-gap*vx,y-py-gap*vy)
                size=max(boxes[i][2:4])
                ratio=max(size,t['size'])/max(1,min(size,t['size']))
                if ratio>2.2:continue
                # Compare predicted and last position so stopped objects keep their identity.
                distance=min(distance,hypot(x-px,y-py)+min(24,hypot(vx,vy)*.75))
                if distance<max(42,min(180,size*.88))*(1+.12*t['miss']):
                    candidates.append((distance+12*(ratio-1)+3*t['miss'],i,j))
        available=set(range(len(self.tracks)))
        pairs={}
        options={}
        for _,i,j in sorted(candidates):
            options.setdefault(i,[]).append(j)
            if j in available and i not in pairs:
                available.remove(j)
                pairs[i]=self.tracks[j]
        # If a detection has only one possible track, try moving its owner
        # to an unused alternative before creating a second identity.
        owners={j:i for i,t in pairs.items() for j in options[i] if self.tracks[j] is t}
        for i,choices in options.items():
            if i in pairs:continue
            for j in choices:
                owner=owners[j]
                alt=next((k for k in options[owner] if k in available),None)
                if alt is not None:
                    available.remove(alt)
                    owners[alt],owners[j]=owner,i
                    pairs[owner],pairs[i]=self.tracks[alt],self.tracks[j]
                    break
        new=[]
        nx,ny=normal(region,direction)
        a,b,c,d=region
        for i,(x,y) in enumerate(centers):
            t=pairs.get(i,dict(point=(x,y),done=False,miss=0))
            px,py=t['point']
            gap=t['miss']+1
            vx,vy=t.get('speed',(0,0))
            weight=.75 if t.get('moving') else 1
            speed=(weight*(x-px)/gap+(1-weight)*vx,weight*(y-py)/gap+(1-weight)*vy)
            t.update(point=(x,y),speed=speed,miss=0,size=max(boxes[i][2:4]),moving='speed' in t)
            if not t['done']:
                if mode==2:
                    t['done']=inside((x,y),region)
                else:
                    side=(x-a)*nx+(y-b)*ny
                    if abs(side)>=2:
                        old=t.get('last')
                        t['last']=(x,y,side)
                        if old and side*old[2]<0 and (direction==4 or side>0):
                            k=old[2]/(old[2]-side)
                            u=old[0]+k*(x-old[0])-a
                            v=old[1]+k*(y-old[1])-b
                            t['done']=0<=u*(c-a)+v*(d-b)<=(c-a)**2+(d-b)**2
                if t['done']:
                    self.total+=1
            new.append(t)
        for j in available:
            t=self.tracks[j]
            t['miss']+=1
            if t['miss']<=(7 if t.get('moving') else 4):
                new.append(t)
        self.tracks=new
        return visible

