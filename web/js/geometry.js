'use strict'
// Station coordinates are fractions of the source image, independent of display size.
function geometry(st){
 if(st.region)return st.region.slice()
 const f=st.line/100
 return !st.mode?[0,0,1,f]:st.direction<2?[f,0,f,1]:[0,f,1,f]
}
function pixels(region,w,h){return region.map((n,i)=>n*(i%2?h:w))}
function inside(p,[x,y,a,b]){
 return p[0]>=Math.min(x,a)&&p[0]<=Math.max(x,a)&&p[1]>=Math.min(y,b)&&p[1]<=Math.max(y,b)
}
function normal([x,y,a,b],direction){
 let nx=b-y,ny=x-a
 const length=Math.hypot(nx,ny)||1
 const sign=([nx,-nx,ny,-ny,1][direction]<0)?-1:1
 return [sign*nx/length,sign*ny/length]
}
function updateTrack(t,p,segment,direction,area){
 if(t.done)return false
 if(area){
   if(!inside(p,segment))return false
   return t.done=true
 }
 const [x,y,a,b]=segment,[nx,ny]=normal(segment,direction)
 const side=([u,v])=>(u-x)*nx+(v-y)*ny
 const current=side(p)
 if(Math.abs(current)<2)return false
 const previous=t.anchor
 t.anchor=p
 if(!previous)return false
 const old=side(previous)
 if(old*current>=0||direction!==4&&old>0)return false
 const ratio=old/(old-current)
 const u=previous[0]+ratio*(p[0]-previous[0]),v=previous[1]+ratio*(p[1]-previous[1])
 const along=((u-x)*(a-x)+(v-y)*(b-y))/((a-x)**2+(b-y)**2)
 if(along>=0&&along<=1)return t.done=true
 return false
}
function paintRegion(c,w,h,region,mode,direction,handles=false){
 const seg=pixels(region,w,h),[x,y,a,b]=seg
 const size=Math.max(2,Math.min(w,h)/135)
 c.save()
 c.lineWidth=size;c.strokeStyle='#ffcf48';c.fillStyle='#ffcf48'
 function line(x1,y1,x2,y2){
   c.beginPath();c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke()
 }
 if(!mode){
   const left=Math.min(x,a),top=Math.min(y,b),width=Math.abs(x-a),height=Math.abs(y-b)
   c.fillStyle='#021c2499'
   c.fillRect(0,0,w,top);c.fillRect(0,top+height,w,h-top-height)
   c.fillRect(0,top,left,height);c.fillRect(left+width,top,w-left-width,height)
   c.strokeRect(left,top,width,height)
 }else{
   line(x,y,a,b)
   const [nx,ny]=normal(seg,direction),cx=(x+a)/2,cy=(y+b)/2
   for(const s of direction===4?[1,-1]:[1]){
     const dx=nx*s*size,dy=ny*s*size,tx=cx+dx*10,ty=cy+dy*10
     line(cx,cy,tx,ty)
     for(const k of [-1,1])line(tx,ty,tx-4*dx+k*3*dy,ty-4*dy-k*3*dx)
   }
 }
 if(handles){
   c.fillStyle='#fff'
   for(const [u,v] of mode?[[x,y],[a,b]]:[[x,y],[a,b],[x,b],[a,y]]){
     c.beginPath();c.arc(u,v,size*2.2,0,Math.PI*2);c.fill();c.stroke()
   }
 }
 c.restore()
}

