'use strict'
const $=id=>document.getElementById(id), val=id=>$(id).value
const video=$('video'), canvas=$('view'), ctx=canvas.getContext('2d')
const sessionSlot=location.pathname==='/phone'?'counter-full-phone':'counter-controller'
function tabAccess(){
 try{return sessionStorage.getItem(sessionSlot)||''}catch{return ''}
}
let key=location.hash.slice(1).trim()||tabAccess(),cloudDashboard=false
let stations=[],records=[],profiles=[],catalog=[],corrections=[],sessionId,frameCount=0,depth=0
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')
let running=false,paused=false,epoch=0,source,stream,url,photo,started,total=0,offset=0,tracks=[],seq=0,last=0,busy=false
async function request(path,body,access,accept='*/*'){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),path.startsWith('world/')?120000:10000)
 let r
 const headers={'X-Key':access,'X-Counter-App':'controller',Accept:accept}
 if(path==='stream-ready')headers['X-Wait']='1'
 try{r=await fetch('/'+path,{method:body?'POST':'GET',headers,body,signal:controller.signal})}
 finally{clearTimeout(timer)}
 return r
}
async function api(path,body){
 let access=key
 let r=await request(path,body,access)
 if(path==='config'&&r.status===403&&!running){
   const saved=tabAccess()
   if(saved&&saved!==access){
     access=saved
     r=await request(path,body,access)
   }
 }
 if(r.status===403){
   if(r.headers.get('X-PixCount-Cloud')==='1'&&location.pathname==='/')cloudDashboard=true
   if(!running)showReconnect()
   throw Error('Access ended. Reconnect with the current link.')
 }
 if(!r.ok)throw Error((await r.json()).error||'Connection failed. Open the current launcher link or scan again.')
 if(path==='config'){
   key=access
   try{sessionStorage.setItem(sessionSlot,key)}catch{}
   $('reconnect').hidden=true
 }
 return (path==='qr'||path==='camera-qr'||path==='xlsx')?r.blob():r.json()
}
function labels(){
 const moving=$('mode').selectedIndex
 $('directionLabel').hidden=!moving
 $('line').max=moving?95:100
 $('position').textContent=(moving?'Line position · ':'Area from top · ')+val('line')+'%'
 $('threshold').textContent=val('conf')+'%'
 $('metric').textContent=moving?'LINE CROSSINGS':entries?'AREA ARRIVALS':'OBJECTS IN AREA'
 $('setupCamera').hidden=!cameraHost||cameraPaired||$('source').selectedIndex!==2
 $('cameraDevices').hidden=$('source').selectedIndex!==0
 $('file').hidden=$('source').selectedIndex!==1
 $('start').textContent=$('source').selectedIndex===3?'Share camera':'Start session'
}
let region=[0,0,1,1],entries=false
function station(){
 const st=stations[$('station').selectedIndex]
 if(!st)return
 region=geometry(st);entries=!!st.entries
 $('mode').selectedIndex=st.mode
 $('direction').selectedIndex=st.direction
 labels()
 $('line').value=st.line
 labels()
 $('geometryInfo').textContent=stationDescription(st);setupDrawing()
}
$('station').onchange=station
for(const i of ['line','mode','conf','source'])$(i).oninput=labels
function show(){
 let t=+val('target'),n=Math.max(0,total+offset)
 $('count').textContent=n
 $('goal').textContent=t?'/ '+t+(n>=t?' · Target reached':''):''
 $('bar').hidden=!t
 $('bar').max=t||1
 $('bar').value=n
 updateAccuracy()
}
function crossings(points,segment,direction,area=false){
 const remaining=new Set(tracks),fresh=[]
 const candidates=[]
 points.forEach((p,i)=>tracks.forEach(t=>{
   const dx=p[0]-t.p[0],dy=p[1]-t.p[1],gap=t.age+1
   const ratio=Math.max(p[2],t.p[2])/Math.max(1,Math.min(p[2],t.p[2]))
   if(ratio>2.2)return
   const dist=Math.min(Math.hypot(dx-gap*t.vx,dy-gap*t.vy),Math.hypot(dx,dy)+Math.min(24,Math.hypot(t.vx,t.vy)*.75))
   if(dist<Math.max(42,Math.min(180,p[2]*.88))*(1+.12*t.age))candidates.push([dist+12*(ratio-1)+3*t.age,i,t])
 }))
 const match=new Map(),owners=new Map(),options=new Map()
 for(const [,i,t] of candidates.sort((a,b)=>a[0]-b[0])){
   if(!options.has(i))options.set(i,[])
   options.get(i).push(t)
   if(match.has(i)||!remaining.has(t))continue
   owners.set(t,i)
   match.set(i,t);remaining.delete(t)
 }
 for(const [i,choices] of options){
   if(match.has(i))continue
   for(const t of choices){
     const owner=owners.get(t),alt=options.get(owner).find(k=>remaining.has(k))
     if(!alt)continue
     remaining.delete(alt);owners.set(alt,owner);owners.set(t,i)
     match.set(owner,alt);match.set(i,t);break
   }
 }
 points.forEach((p,i)=>{
   const t=match.get(i)||{done:false}
   if(updateTrack(t,p,segment,direction,area))total++
   const weight=t.moving ? .75 : 1
   const vx=t.p?weight*(p[0]-t.p[0])/(1+t.age)+(1-weight)*t.vx:0
   const vy=t.p?weight*(p[1]-t.p[1])/(1+t.age)+(1-weight)*t.vy:0
   fresh.push(Object.assign(t,{p,age:0,vx,vy,moving:!!t.p}))
 })
 tracks=fresh.concat([...remaining].filter(t=>++t.age<=(t.moving?7:4)))
}
function draw(boxes,alreadyCounted=false){
 const w=canvas.width,h=canvas.height,d=$('direction').selectedIndex,moving=$('mode').selectedIndex
 const segment=pixels(region,w,h)
 if(!alreadyCounted&&(moving||entries))crossings(boxes.map(([x,y,a,b])=>[x+a/2,y+b/2,Math.max(a,b)]),segment,d,!moving)
 if(!alreadyCounted&&!moving){
   boxes=boxes.filter(([x,y,a,b])=>inside([x+a/2,y+b/2],segment))
   if(!entries)total=boxes.length
 }
 const mean=boxes.reduce((sum,b)=>sum+b[4],0)/boxes.length
 $('frameScore').textContent=boxes.length?'Mean '+(val('object').startsWith('custom/')?'match score':'confidence')+' this frame · '+Math.round(mean*100)+'%':'No matches in zone'
 paintRegion(ctx,w,h,region,moving,d)
 ctx.lineWidth=3;ctx.strokeStyle='#4bf6c7';ctx.font='bold 16px sans-serif'
 for(const [x,y,a,b,s,name] of boxes){
   ctx.strokeRect(x,y,a,b)
   const label=(name||textOf('object'))+' '+Math.round(s*100)+'%',top=Math.max(0,y-24),left=Math.max(0,x)
   ctx.fillStyle='#4bf6c7';ctx.fillRect(left,top,ctx.measureText(label).width+12,24)
   ctx.fillStyle='#092f34';ctx.fillText(label,left+5,top+18)
 }
 show()
}
const buffer=document.createElement('canvas')
const jpeg=()=>new Promise(resolve=>buffer.toBlob(resolve,'image/jpeg',source===3 ? .78 : .92))
async function imageOf(src){const img=new Image();img.src=src;await img.decode();return img}
async function receiveFrame(ack){
 const response=await request('frame/'+ack,null,key,'image/jpeg')
 if(!response.ok)throw Error(response.status===403?'Access ended. Reconnect with the current link.':'Camera stream unavailable.')
 if(!response.headers.has('X-Sequence'))return response.json()
 return {seq:Number(response.headers.get('X-Sequence')),depth:Number(response.headers.get('X-Depth')),
   details:response.headers.get('X-Details')==='1',jpeg:await response.blob()}
}
function fitFrame(surface,w,h){
 const width=Math.floor(w),height=Math.floor(h)
 if(surface.width!==width||surface.height!==height){surface.width=width;surface.height=height}
}
async function seekTo(t){
 await new Promise((resolve,reject)=>{
   const done=()=>{
     clearTimeout(timer);video.removeEventListener('seeked',done);resolve()
   }
   const timer=setTimeout(()=>{video.removeEventListener('seeked',done);reject(Error('Video seek timed out. Try a browser-compatible MP4.'))},10000)
   video.addEventListener('seeked',done)
   video.currentTime=t
 })
}
let nextPreviewAt=0,previewBusy=false
function sharePreview(id){
 if(source!==2||!cameraPaired||previewBusy||Date.now()<nextPreviewAt||!frameCount)return
 const path='camera-preview/'+alertListener+'/'+Math.max(0,total+offset)+'/'+(+val('target')||0)
 nextPreviewAt=Date.now()+350
 previewBusy=true
 canvas.toBlob(async blob=>{
   try{if(blob&&id===epoch)await api(path,blob)}
   catch{} // The phone falls back to its unprocessed video.
   finally{previewBusy=false}
 },'image/jpeg',.76)
}
async function frame(id){
 if(id!==epoch||paused||!running)return
 try{
   let input=photo||video,nextSeq=seq,previewRequested=false,remoteFrame=false
   if(source===3){
     if(outbox.length)return setTimeout(()=>frame(id),100)
     if(senderBusy){
       try{senderBusy=!(await api('stream-ready')).ready}
       catch{$('status').textContent='Reconnecting…';return setTimeout(()=>frame(id),700)}
       if(id!==epoch||paused)return
       if(senderBusy){$('status').textContent='Waiting for PC';return setTimeout(()=>frame(id),0)}
     }
   }
   if(source===1&&!photo&&frameCount){
     await seekTo(Math.min(video.duration-.001,frameCount/15))
     if(id!==epoch||paused)return
   }
   if(source===2){
     const data=await receiveFrame(seq);depth=data.depth
     if(id!==epoch||paused)return
     if(data.seq===seq){
       if(Date.now()-last>2000){
         $('status').textContent='Waiting for phone';tracks=[]
         $('note').textContent=cameraPaired?'Open the paired tab on the phone and tap Enable camera. Check both connections. Counting resumes automatically.':'Start sharing from the phone. To pair a new camera, finish this session and choose Add camera on Count.'
       }
       return setTimeout(()=>frame(id),data.jpeg?0:140)
     }
     nextSeq=data.seq;last=Date.now();previewRequested=data.details
     $('note').textContent=''
     if(data.jpeg){
       const url=URL.createObjectURL(data.jpeg)
       try{input=await imageOf(url)}finally{URL.revokeObjectURL(url)}
       remoteFrame=true
     }else input=await imageOf('data:image/jpeg;base64,'+data.image)
   }
   if(id!==epoch||paused)return
   if(source===0&&stream?.getVideoTracks()[0]?.muted){
     return setTimeout(()=>frame(id),200)
   }
   incomingAt=Date.now()
   let w=input.videoWidth||input.naturalWidth,h=input.videoHeight||input.naturalHeight
   const scale=Math.min(1,900/Math.max(w,h))
   fitFrame(buffer,w*scale,h*scale)
   buffer.getContext('2d').drawImage(input,0,0,buffer.width,buffer.height)
   canvas.hidden=false;$('empty').hidden=true
   const blob=remoteFrame&&scale===1?'frame:'+nextSeq:await jpeg()
   if(id!==epoch||paused)return
   if(source===3){
     outbox.push({id:'live-'+uuid(),blob})
     transmit()
     fitFrame(canvas,buffer.width,buffer.height);ctx.drawImage(buffer,0,0)
     return setTimeout(()=>frame(id),85)
   }
   if(isWorld()&&!frameCount)$('status').textContent='Loading YOLO-World?'
   const results=await detectChannels(blob,id)
   if(id!==epoch||paused)return
   fitFrame(canvas,buffer.width,buffer.height);ctx.drawImage(buffer,0,0)
   countChannels(results);seq=nextSeq;frameCount++;observeFrame()
   if(previewRequested)sharePreview(id)
   $('status').textContent=source===2&&depth>1?'Live · '+(depth-1)+' queued':'Live'
   if(source===1&&!photo)$('status').textContent='Analyzing · '+Math.min(100,Math.round(100*video.currentTime/video.duration))+'%'
   if(photo||source===1&&frameCount>Math.ceil(video.duration*15)){pause();$('status').textContent='Review count';$('start').hidden=true;return}
   setTimeout(()=>frame(id),source===2?0:25)
 }catch(e){if(id===epoch&&source===2&&e.name!=='Error'){$('status').textContent='Reconnecting…';return setTimeout(()=>frame(id),800)}
 if(id===epoch){pause();$('note').textContent=e.message}}
}
function pause(){
 if(source!==3)pauseRun()
 paused=true;epoch++;video.pause()
 if(stream)stream.getTracks().forEach(t=>t.enabled=false)
 $('status').textContent='Paused';$('start').textContent='Resume'
}
async function openDeviceStream(){
 const constraints=val('device')?{deviceId:{exact:val('device')}}:{facingMode:'environment'}
 stream=await navigator.mediaDevices.getUserMedia({video:{...constraints,width:{ideal:960}},audio:false})
 video.srcObject=stream
 const current=stream
 current.getVideoTracks()[0]?.addEventListener('ended',()=>{
   if(current!==stream||paused||!running)return
   if(run)cameraOffline()
   pause()
   $('note').textContent='Camera disconnected. Reconnect and resume.'
 })
}
$('start').onclick=async()=>{
 if(busy)return
 if(running&&!paused)return pause()
 if(!running){
   for(const field of ['target','idleSeconds','motionSeconds','warnScore']){
     if($(field).validity?.valid===false){$('advanced').open=true;const section=$(field).closest('details');if(section)section.open=true}
     if(!$(field).reportValidity())return
   }
 }
 if(!running&&$('source').selectedIndex!==3&&isWorld()&&!checkWorld())return
 if(!running&&restoreRun&&$('source').selectedIndex!==restoreRun.source){$('note').textContent='Cancel recovery on Count to change the source.';return}
 $('demo').disabled=true
 busy=true
 try{
   if(!running){
     source=$('source').selectedIndex
     if(val('object')==='custom/demo-rings'&&source!==1&&source!==3){
       $('object').value='detect/0';selectObject()
       $('batch').value='';$('target').value=''
       $('note').textContent='The washer sample is for testing. Person is selected for live input. Choose your object and press Start session.'
       $('demo').disabled=false
       return
     }
     if(source===1){
       const file=$('file').files[0]
       if(!file)throw Error('Choose a photo or video first.')
       if(file.type.startsWith('image')&&$('mode').selectedIndex)throw Error('Choose Instant for a still image. Crossing counts need motion.')
       url=URL.createObjectURL(file)
       if(file.type.startsWith('image'))photo=await imageOf(url)
       else video.src=url
     }else if(source===2){alertListener=uuid();seq=await api('listen',alertListener);last=0;depth=0}
     else{
       if(!navigator.mediaDevices)throw Error('Camera unavailable. Use a secure browser connection or choose a file.')
       await openDeviceStream()
     }
     $('verified').value='';$('frameScore').textContent='';total=offset=frameCount=0;corrections=[];sessionId=uuid();tracks=[];started=new Date().toISOString();show()
     if(source!==3)beginRun()
     running=true;sessionOpened();$('settings').disabled=true;$('finish').hidden=false
     $('stats').hidden=source===3
     $('finish').textContent=source===3?'Stop sharing':'Finish & save'
     $('adjust').disabled=$('minus').disabled=$('plus').disabled=false
   }
   if(stream?.getVideoTracks()[0]?.readyState==='ended')await openDeviceStream()
   if(stream)stream.getTracks().forEach(t=>t.enabled=true)
   if(!photo&&source!==2){
     if(source!==1)await video.play()
     else if(!frameCount||!Number.isFinite(video.duration)){
       await video.play();video.pause()
       if(!Number.isFinite(video.duration))throw Error('Choose a video with a known duration.')
       await seekTo(0)
     }
   }
   paused=false;$('start').textContent='Pause';$('status').textContent='Starting…'
   $('note').textContent=source===3?'Keep this screen open. Select Paired phone on your PC.':''
   if(source!==3)resumeRun()
   frame(++epoch)
 }catch(e){if(!running||!frameCount)stop();else pause();$('note').textContent=e.message}
 finally{busy=false}
}
function stop(){
 finishRun();epoch++;running=false;paused=false
 stream?.getTracks().forEach(t=>t.stop())
 video.pause();video.srcObject=null;video.removeAttribute('src');video.load()
 if(url)URL.revokeObjectURL(url)
 $('verified').value='';$('frameScore').textContent='';stream=url=photo=null;video.playbackRate=1;$('demo').disabled=false
 $('finish').hidden=$('view').hidden=true
 $('stats').hidden=$('settings').disabled=$('start').hidden=$('empty').hidden=false
 $('adjust').disabled=$('minus').disabled=$('plus').disabled=true
 $('status').textContent='Ready';$('note').textContent='';total=offset=0;show();labels();sessionClosed()
}
