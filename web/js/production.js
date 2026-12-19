'use strict'
let run=null,runs=[],restoreRun=null,clockTimer,activeSince=0,lastFrameAt=0,lastChangeAt=0,previousSignature='',savedAt=0,writeChain=Promise.resolve()
const thumb=document.createElement('canvas')
thumb.width=32;thumb.height=20
async function readRuns(){
 try{runs=await api('runs')}catch{runs=[]}
}
function recoveryList(){
 const drafts=runs.filter(r=>!records.some(row=>row[14]===r.id)&&r.frames&&!r.dismissed)
 $('recovery').hidden=running||!drafts.length
 $('cancelResume').hidden=!restoreRun
 $('drafts').replaceChildren(...drafts.map(r=>rowButton(r.label+' · '+Math.max(0,r.total+r.offset),new Date(r.updated).toLocaleString()+' · '+(r.batch||'No batch')+' · Resume',async()=>{
   try{
     if(running)return
     if(!confirm('Resume this checkpoint? Stop the original session first. Live objects in view may be counted again.'))return
     const saved=await api('run/'+r.id)
     if(!saved||records.some(row=>row[14]===r.id))throw Error('Refresh History and check the saved report.')
     if(r.object.startsWith('world/'))setWorld(r.object.slice(6))
     if(!Array.from($('object').options).some(o=>o.value===r.object)||!stations.some(s=>s.id===r.station))throw Error('Restore the original object and station first.')
     cameraChoice(r.source)
     $('object').value=r.object;selectObject()
     $('station').value=r.station;station()
     for(const name of ['batch','target','conf','verified'])$(name).value=r[name]??''
     restoreOptions(saved)
     restoreRun=saved;goPage('setup')
     $('note').textContent='Resuming '+r.label+' at '+Math.max(0,r.total+r.offset)+'. '+(r.source===1?'Select the original file. ':'')+'Return home to cancel.'
   }catch(e){alert(e.message)}
 })))
}
$('cancelResume').onclick=()=>{restoreRun=null;$('note').textContent='';recoveryList()}
function beginRun(){
 const options=productionOptions()
 if(restoreRun){
   const r=restoreRun
   const savedOptions={...warningDefaults,...r.options}
   const changed=Object.keys(options).some(k=>JSON.stringify(options[k])!==JSON.stringify(savedOptions[k]))
   if(r.object!==val('object')||r.station!==val('station')||source!==r.source||changed||JSON.stringify(r.region)!==JSON.stringify(region))throw Error('Use the original setup to resume or cancel recovery on Count.')
   if(source===1&&r.file!==fileTag())throw Error('Choose the original file.')
   sessionId=r.id;total=r.total;offset=r.offset;started=r.started;corrections=r.corrections
   frameCount=photo?0:r.frames
   $('verified').value=r.verified??''
   run=r;run.options=options;restoreRun=null
   logEvent('Session recovered. Check for gaps and repeated objects.',false)
 }else{
   run={id:sessionId,started,source,region:[...region],object:val('object'),station:val('station'),label:textOf('object')+' / '+textOf('station'),file:fileTag(),options,elapsed:0,events:[],counts:[],frames:0,base:0,peak:0}
 }
 initChannels()
 renderAlerts()
 savedAt=0;previousSignature=''
 $('alertText').textContent=$('checkpoint').textContent=$('channelCounts').textContent=''
 $('health').textContent='Waiting for video'
 show()
}
function fileTag(){
 if(source!==1)return ''
 const f=$('file').files[0]
 return [f.name,f.size,f.lastModified].join('/')
}
function elapsedMs(){
 return run.elapsed+(activeSince?Date.now()-activeSince:0)
}
function resumeRun(){
 if(!run)return
 activeSince=lastFrameAt=lastChangeAt=Date.now()
 motionAt=activeSince;incomingAt=activeSince;fpsTimes=[];previousSignature=''
 run.motionAlarm=false;run.cameraAlarm=false
 $('diagnostics').textContent='' 
 run.lastProgress=elapsedMs()
 clearInterval(clockTimer)
 clockTimer=setInterval(tickRun,1000)
}
function pauseRun(){
 if(!run)return
 run.elapsed=elapsedMs();activeSince=0;clearInterval(clockTimer)
 if(frameCount)saveRun()
}
function finishRun(){
 clearInterval(clockTimer);activeSince=0;run=null
 $('pendingBadge').hidden=true
}
function saveRun(final=false){
 if(!run||!frameCount)return Promise.resolve()
 const trackState=source===1&&!photo?channels.map(c=>c.tracks):[]
 const data={...run,trackState,paused:!activeSince,device:source===0?$('device').selectedOptions[0]?.textContent:val('source'),batch:val('batch'),target:val('target'),conf:val('conf'),verified:verification(),total,offset,corrections,frames:frameCount,elapsed:elapsedMs(),updated:new Date().toISOString()}
 const body=JSON.stringify(data)
 savedAt=Date.now()
 const job=writeChain.then(()=>api('runs',body))
 writeChain=job.then(()=>{$('checkpoint').textContent='Checkpoint saved · '+new Date(data.updated).toLocaleTimeString()},()=>{$('checkpoint').textContent='Checkpoint failed. Check the connection.'})
 return final?job:writeChain
}
function logEvent(message,snapshot=true,alert=false){
 if(!run)return
 const event={message,time:new Date().toISOString(),alert}
 if(snapshot&&run.options.snapshots&&frameCount){
   const image=document.createElement('canvas')
   image.width=320;image.height=Math.round(canvas.height*320/canvas.width)
   image.getContext('2d').drawImage(canvas,0,0,image.width,image.height)
   event.image=image.toDataURL('image/jpeg',.65)
   const older=run.events.filter(e=>e.image)
   if(older.length>=6)delete older[0].image
 }
 run.events.push(event)
 if(run.events.length>100)run.events.shift()
 $('alertText').textContent=localAlert(message)
 if(alert)renderAlerts()
}
function tickRun(){
 if(!run||paused)return
 const stale=Date.now()-lastFrameAt>5000
 const health=stale?'No new frames for 5 seconds':run.quality||(Date.now()-lastChangeAt>8000?'Unchanged view · check for frozen video':'Receiving video')
 if(health!==run.health){
   run.health=health
   if(!stale&&health!=='Receiving video')notifyRun(health)
 }
 $('health').textContent=health+' / '+frameCount+' frames processed'
 diagnostics()
 updatePace()
 if(frameCount&&Date.now()-savedAt>=3000)saveRun()
}
function observeFrame(){
 lastFrameAt=Date.now()
 fpsTimes.push(lastFrameAt)
 if(fpsTimes.length>60)fpsTimes.shift()
 checkDetectionWarnings()
 if(frameCount===1||frameCount%5===0||!previousSignature){
   const c=thumb.getContext('2d',{willReadFrequently:true})
   if(c.getImageData){
     c.drawImage(buffer,0,0,32,20)
     const d=c.getImageData(0,0,32,20).data
     let low=255,high=0,sig=''
     for(let i=0;i<d.length;i+=4){
       const v=(d[i]+d[i+1]+d[i+2])/3
       low=Math.min(low,v);high=Math.max(high,v);sig+=String.fromCharCode(v|0)
     }
     run.quality=high<24||low>235||high-low<12?'Dark, washed out or obstructed view':''
     let changed=0
     for(let i=0;i<sig.length;i++)if(Math.abs(sig.charCodeAt(i)-previousSignature.charCodeAt(i))>18)changed++
     if(!previousSignature||changed>=10){motionAt=Date.now();run.motionAlarm=false}
     if(sig!==previousSignature){lastChangeAt=Date.now();previousSignature=sig}
   }
 }
 processProgress()
 tickRun()
}
function afterCorrection(){if(run){processProgress();saveRun()}}
let reportKey
async function showEvidence(id){
 reportKey=id
 const root=$('evidence');root.replaceChildren()
 if(!runs.some(r=>r.id===id))return
 try{
   const data=await api('run/'+id)
   if(!data||id!==reportKey)return
   const line=document.createElement('p')
   line.textContent=[data.options.shift,...data.counts.map(c=>c.name+' × '+c.n)].filter(Boolean).join(' · ')
   root.append(line)
   for(const event of data.events){
     const p=document.createElement('p')
     p.textContent=new Date(event.time).toLocaleString()+' · '+localAlert(event.message)
     if(event.alert)p.textContent+=event.ack?' / '+tr('Acknowledged')+' '+event.ack.by+' / '+new Date(event.ack.time).toLocaleString():' / '+tr('Unacknowledged')
     root.append(p)
     if(event.image){const img=new Image();img.src=event.image;img.alt=event.message;root.append(img)}
   }
 }catch{if(id===reportKey)root.textContent='Event details unavailable. Refresh and try again.'}
}
function populateOptions(){
 const restricted=val('restricted')
 $('restricted').replaceChildren(new Option(tr('Off'),''),...stations.filter(s=>!s.mode).map(s=>new Option(s.name,s.id)))
 if(stations.some(s=>!s.mode&&s.id===restricted))$('restricted').value=restricted
 if(!$('device').options.length)$('device').replaceChildren(new Option('Automatic',''))
 for(const [name,items] of [['extraProducts',Array.from($('object').options).filter(o=>o.value!=='custom/demo-rings'&&!o.value.startsWith('world/')).map(o=>[o.textContent,o.value])],['extraLines',stations.map(s=>[s.name+' / '+tr(s.mode?'Line':'Area'),s.id])]]){
   const before=selectedValues(name)
   $(name).replaceChildren(...items.map(([text,value])=>new Option(text,value)))
   for(const option of $(name).options)option.selected=before.includes(option.value)
 }
}
function selectedValues(name){
 return Array.from($(name).options).filter(o=>o.selected).map(o=>o.value)
}
function productionOptions(){
 return {products:selectedValues('extraProducts').filter(x=>x!==val('object')),lines:selectedValues('extraLines').filter(x=>x!==val('station')),shift:val('shift').trim(),idle:+val('idleSeconds')||0,scan:!!$('scanCodes').checked,snapshots:!!$('snapshots').checked,sound:!!$('sound').checked,motion:+val('motionSeconds')||0,warn:+val('warnScore')||0,restricted:val('restricted')||'',operator:val('operator').trim()}
}
function restoreOptions(r){
 const o=r.options
 for(const [id,values] of [['extraProducts',o.products],['extraLines',o.lines]])for(const item of $(id).options)item.selected=values.includes(item.value)
 $('motionSeconds').value=o.motion||'';$('warnScore').value=o.warn||''
 $('restricted').value=o.restricted||'';$('operator').value=o.operator||''
 $('shift').value=o.shift;$('idleSeconds').value=o.idle
 $('scanCodes').checked=o.scan;$('snapshots').checked=o.snapshots;$('sound').checked=o.sound
}
action('findDevices',async()=>{
 if(!navigator.mediaDevices?.enumerateDevices)throw Error('Use the launcher on this PC or a camera-enabled HTTPS browser.')
 const devices=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='videoinput'&&d.deviceId)
 if(!devices.length)throw Error('Enable camera access by starting a device session first.')
 $('device').replaceChildren(new Option('Automatic',''),...devices.map((d,i)=>new Option(d.label||'Camera '+(i+1),d.deviceId)))
})
$('anotherStation').onclick=()=>window.open(location.href,'_blank','noopener')
let channels=[],products=[],soundContext
function initChannels(){
 products=[...(isWorld()?worldLabels().map(word=>'world/'+word):[run.object]),...run.options.products]
 channels=[]
 for(const id of [run.station,...run.options.lines]){
   const stationInfo=stations.find(s=>s.id===id)
   for(const product of products){
     const productName=product.startsWith('world/')?product.slice(6):Array.from($('object').options).find(o=>o.value===product).textContent
     const before=run.counts.find(c=>c.station===id&&c.product===product)
     channels.push({product,station:id,definition:stationInfo,productName,name:stationInfo.name+' / '+productName,n:before?.n||0,tracks:run.trackState?.[channels.length]||[]})
   }
 }
 if(run.options.sound&&window.AudioContext){
   soundContext??=new AudioContext()
   soundContext.resume().catch(()=>{})
 }
}
async function detectChannels(blob,id){
 const frames=new Map()
 if(isWorld()){
   const words=worldLabels()
   const groups=await api('world/'+(+val('conf')/100)+'/'+encodeURIComponent(words.join(',')),blob)
   if(id!==epoch)return
   if(groups.length!==words.length)throw Error('YOLO-World returned an unexpected class list.')
   words.forEach((word,i)=>frames.set('world/'+word,groups[i]))
 }
 for(const product of products){
   if(product.startsWith('world/'))continue
   if(id!==epoch)return
   const threshold=product===val('object')?+val('conf'):profiles.find(p=>'custom/'+p.id===product)?.conf||35
   frames.set(product,await api(product+'/'+threshold/100,blob))
 }
 if(id===epoch&&run.options.restricted){
   frames.people=await api('detect/0/0.45',blob)
 }
 if(id===epoch&&run.options.scan&&frameCount%8===0){
   try{
     const codes=await api('codes',blob)
     if(id===epoch&&codes.length&&codes.join()!==run.codes?.join()){
       run.codes=codes;logEvent('SKU scan · '+codes.join(', '),false)
     }
   }catch{if(id===epoch)$('alertText').textContent='Code scan unavailable. Counting continues.'}
 }
 return frames
}
function countChannels(frames){
 // Resolve near-identical detections across profiles before totals are added.
 if(frames.size>1){
   const ranked=[]
   for(const [product,boxes] of frames)for(const box of boxes)ranked.push({product,box})
   const retained=[]
   for(const candidate of ranked.sort((a,b)=>b.box[4]-a.box[4])){
     const [x,y,w,h]=candidate.box
     if(retained.some(({product,box:[u,v,a,b]})=>{
       if(product===candidate.product)return false
       const overlap=Math.max(0,Math.min(x+w,u+a)-Math.max(x,u))*Math.max(0,Math.min(y+h,v+b)-Math.max(y,v))
       return overlap>.72*(w*h+a*b-overlap)
     }))continue
     retained.push(candidate)
   }
   for(const product of frames.keys())frames.set(product,retained.filter(c=>c.product===product).map(c=>c.box))
 }
 const combined=[]
 let sum=0
 for(const c of channels){
   const primary=c.station===run.station
   const st=c.definition
   const gate=pixels(geometry(st),canvas.width,canvas.height)
   const boxes=frames.get(c.product)
   const visible=st.mode?boxes:boxes.filter(([x,y,w,h])=>inside([x+w/2,y+h/2],gate))
   if(st.mode||st.entries){
     tracks=c.tracks;total=c.n
     crossings(boxes.map(([x,y,w,h])=>[x+w/2,y+h/2,Math.max(w,h)]),gate,st.direction,!st.mode)
     c.tracks=tracks;c.n=total
   }else c.n=visible.length
   if(primary){
     sum+=c.n
     for(const b of visible)combined.push([...b,c.productName])
   }
 }
 tracks=channels[0].tracks;total=sum
 draw(combined,true)
 for(const id of run.options.lines){
   const st=stations.find(s=>s.id===id)
   paintRegion(ctx,canvas.width,canvas.height,geometry(st),st.mode,st.direction)
 }
 run.lowest=combined.length?Math.min(...combined.map(b=>b[4])):null
 const restricted=stations.find(s=>s.id===run.options.restricted&&!s.mode)
 if(restricted){
   const [x,y,x2,y2]=pixels(geometry(restricted),canvas.width,canvas.height)
   run.intrusion=(frames.people||[]).some(([u,v,w,h])=>inside([u+w/2,Math.min(canvas.height,v+h)],[x,y,x2,y2]))
   paintRestricted(ctx,canvas.width,canvas.height,restricted)
 }
 run.counts=channels.map(({station,product,name,n})=>({station,product,name,n}))
 $('channelCounts').textContent=run.counts.map(c=>c.name+' × '+c.n).concat(run.codes||[]).join(' · ')
}
function paintRestricted(c,w,h,station){
 const [x,y,u,v]=pixels(geometry(station),w,h)
 c.save();c.strokeStyle='#ff685e';c.lineWidth=3
 c.strokeRect(x,y,u-x,v-y)
 c.fillStyle='#ff685e';c.font='bold 14px Segoe UI'
 c.fillText(tr('Restricted area'),Math.min(x,u)+6,Math.min(y,v)+20)
 c.restore()
}
let alertListener='',alertDelivery=Promise.resolve()
function notifyRun(message){
 logEvent(message,true,true)
 if(source===2&&alertListener&&(cameraHost||location.protocol==='http:')){
   const level=message.startsWith('Target reached')?'goal':/^(Over target|Person in restricted area|Camera feed interrupted)/.test(message)?'urgent':'warning'
   const body=JSON.stringify({listener:alertListener,id:uuid(),level,message:localAlert(message).slice(0,400)})
   const current=run
   alertDelivery=alertDelivery.then(()=>api('camera-alert',body)).catch(()=>{
     if(run===current)$('alertText').textContent=localAlert(message)+' · Phone alert delivery failed'
   })
 }
 if(soundContext&&run.options.sound){
   const tone=soundContext.createOscillator(),gain=soundContext.createGain()
   gain.gain.value=.08;tone.connect(gain);gain.connect(soundContext.destination)
   tone.start();tone.stop(soundContext.currentTime+.28)
 }
}
function processProgress(){
 if(total>(run.previous??0)){run.lastProgress=elapsedMs();run.stalled=false}
 run.previous=total
 const target=+val('target')
 if(target&&total+offset>=target&&!run.reached){run.reached=true;notifyRun('Target reached · '+target)}
 if(target&&total+offset>target&&!run.over){run.over=true;notifyRun('Over target / '+(total+offset)+' > '+target)}
 if(run.options.snapshots&&frameCount===1&&!run.firstCaptured){logEvent('First processed frame');run.firstCaptured=true}
}
function updatePace(){
 const moving=$('mode').selectedIndex||entries
 const duration=source===1&&!photo?frameCount/15:elapsedMs()/1000
 const rate=duration>0?total*60/duration:0
 $('pace').textContent=moving?rate.toFixed(1)+' / min · '+Math.round(rate*60)+' / hour':'Instant count · '+frameCount+' frames'
 if(moving&&run.options.idle&&!run.stalled&&elapsedMs()-run.lastProgress>=1000*run.options.idle&&Date.now()-lastFrameAt<5000){
   run.stalled=true;notifyRun('No increase for '+run.options.idle+' seconds. Check the line.')
 }
}
function analytics(rows){
 let tested=0,error=0,verified=0,checked=0
 const days=new Map(),groups=new Map(),meta=new Map(runs.map(r=>[r.id,r]))
 for(const row of rows){
   const shift=meta.get(row[14])?.options?.shift||'Unassigned'
   const date=new Date(row[0])
   const day=date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')+'-'+String(date.getDate()).padStart(2,'0')
   days.set(day,(days.get(day)||0)+Number(row[8]))
   groups.set(shift,(groups.get(shift)||0)+Number(row[8]))
   if(row.length>=17&&row[16]!==''&&row[16]!=null){
     tested++;verified+=Number(row[16]);error+=Math.abs(row[15]-row[16])
     if(row[15]===row[16])checked++
   }
 }
 $('summaryStats').textContent=rows.length+' sessions · '+rows.reduce((sum,row)=>sum+Number(row[8]),0)+' summed final counts · '+rows.filter(r=>+r[7]>0&&r[8]>=+r[7]).length+' targets reached'
 $('accuracyStats').textContent=tested?tested+' verified · '+checked+' exact matches · '+error+' absolute error across '+verified+' verified units':'Enter an independent verified count during a session to compare results.'
 $('byShift').textContent=Array.from(groups,([name,n])=>name+' · '+n).join('   /   ')
 const maximum=Math.max(1,...days.values())
 $('byDay').replaceChildren(...Array.from(days.keys()).sort().reverse().slice(0,7).map(day=>{
   const label=document.createElement('label'),bar=document.createElement('progress')
   label.textContent=day+' / '+days.get(day);bar.max=maximum;bar.value=days.get(day)
   label.append(bar);return label
 }))
 $('printHistory').disabled=$('excel').disabled=!rows.length
}
function downloadReport(blob,name){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(blob);a.download=name;a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),15000)
}
function exportMatrix(){
 const map=new Map(runs.map(r=>[r.id,r]))
 return [[...headers,'Shift','Products and lines','Active seconds','Last scanned codes'],...matchingRows().map(r=>{
   const item=map.get(r[14])
   return [...r.slice(0,15),...audit(r),item?.options?.shift||'',item?.counts.map(c=>c.name+' x '+c.n).join(' | ')||'',item?Math.round(item.elapsed/1000):'',item?.codes?.join(', ')||'']
 })]
}
action('excel',async()=>downloadReport(await post('xlsx',exportMatrix()),'Production.xlsx'))
$('printHistory').onclick=()=>{
 const sheet=$('printSheet')
 sheet.replaceChildren()
 const title=document.createElement('h1'),summary=document.createElement('p')
 title.textContent='Pix Count · Production report'
 summary.textContent=new Date().toLocaleString()+' · '+$('summaryStats').textContent+' · '+$('accuracyStats').textContent
 sheet.append(title,summary)
 const table=document.createElement('table')
 sheet.append(table)
 for(const cells of exportMatrix()){
   const row=table.insertRow()
   for(const i of [0,2,3,6,19,7,8,15,16,18,20])row.insertCell().textContent=cells[i]
 }
 sheet.hidden=false
 try{window.print()}finally{sheet.hidden=true}
}
$('archives').hidden=location.protocol!=='http:'
action('backupData',async()=>{
 const backup=JSON.stringify(await api('backup'))
 const blob=new Blob([backup],{type:'application/json'})
 downloadReport(blob,'Counter-backup-'+new Date().toISOString().slice(0,10)+'.json')
 $('restoreStatus').textContent=blob.size>128*1024*1024?'Backup exceeds the 128 MB web restore limit. Keep a separate offline database copy.':'Backup download requested.'
})
action('restoreData',async()=>{
 if(running)throw Error('Finish the current session before restoring.')
 const file=$('restoreFile').files[0]
 if(!file||file.size>128*1024*1024)throw Error('Choose a backup JSON file up to 128 MB.')
 if(!confirm('Import missing items? Existing IDs and profile names will be skipped.'))return
 const result=await api('restore',await file.text())
 $('restoreStatus').textContent=result.added+' added · '+result.skipped+' existing items skipped'
 defaultsApplied=false
 await reloadData()
})

let monitorTimer
$('monitorStations').ontoggle=async()=>{
 clearTimeout(monitorTimer)
 if(!$('monitorStations').open)return
 const root=$('stationFeed')
 try{
   const data=await api('runs')
   const current=data.filter(r=>Date.now()-Date.parse(r.updated)<15000&&!r.paused&&!records.some(row=>row[14]===r.id))
   root.replaceChildren(...current.map(r=>{
     const line=document.createElement('p')
     line.textContent=[r.label,r.device,r.options.shift,Math.max(0,r.total+r.offset)+' counted',r.health,new Date(r.updated).toLocaleTimeString()].filter(Boolean).join(' / ')
     return line
   }))
   if(!current.length)root.textContent='No recent live checkpoints.'
 }catch{root.textContent='Could not reach the host.'}
 if($('monitorStations').open&&page==='home')monitorTimer=setTimeout($('monitorStations').ontoggle,5000)
}

const warningDefaults={motion:0,warn:0,restricted:'',operator:''}
let incomingAt=0,motionAt=0,fpsTimes=[],defaultsApplied=false
function cameraOffline(){
 if(!run||run.cameraAlarm)return
 run.cameraAlarm=true
 notifyRun('Camera feed interrupted')
}
function diagnostics(){
 const now=Date.now(),gap=now-incomingAt
 const connected=source===1||gap<5000
 if(!connected)cameraOffline()
 else if(run.cameraAlarm){
   run.cameraAlarm=false
   motionAt=now
   logEvent('Camera reconnected',false)
 }
 if(connected&&!photo&&frameCount&&now-lastFrameAt<5000&&run.options.motion&&!run.motionAlarm&&now-motionAt>=1000*run.options.motion){
   run.motionAlarm=true
   notifyRun('No movement / '+run.options.motion+' s')
 }
 const recent=fpsTimes.filter(t=>now-t<=5000)
 const fps=recent.length>1?(recent.length-1)*1000/Math.max(1,recent[recent.length-1]-recent[0]):0
 const feed=source===1?'File':!connected?'Disconnected':frameCount?'Connected':'Waiting'
 $('diagnostics').textContent=tr(feed)+' · '+fps.toFixed(1)+' FPS · '+(canvas.width||0)+' × '+(canvas.height||0)+(source===2?' · '+depth+' '+tr('queued'):'')
}
function checkDetectionWarnings(){
 const low=run.options.warn&&run.lowest!=null&&run.lowest*100<run.options.warn
 if(low&&!run.lowAlert)notifyRun('Low recognition score / '+Math.round(run.lowest*100)+'%')
 run.lowAlert=!!low
 if(run.intrusion&&!run.zoneAlert)notifyRun('Person in restricted area / '+(stations.find(s=>s.id===run.options.restricted)?.name||''))
 run.zoneAlert=!!run.intrusion
}
function renderAlerts(){
 const root=$('openAlerts')
 root.replaceChildren()
 if(!run)return
 const current=run
 const pending=run.events.filter(e=>e.alert&&!e.ack).reverse()
 $('pendingBadge').hidden=!pending.length
 $('pendingBadge').textContent=tr('Alerts')+' · '+pending.length
 for(const event of pending){
   const line=document.createElement('div'),message=document.createElement('span'),button=document.createElement('button')
   message.textContent=new Date(event.time).toLocaleTimeString()+' · '+localAlert(event.message)
   button.textContent=tr('Acknowledge')
   button.onclick=()=>{
     if(current!==run||event.ack)return
     event.ack={by:run.options.operator||tr('Operator'),time:new Date().toISOString()}
     $('alertText').textContent=tr('Acknowledged')+' · '+localAlert(event.message)
     renderAlerts();saveRun()
   }
   line.append(message,button);root.append(line)
 }
}
$('pendingBadge').onclick=()=>{
 if(!running)return
 goPage('live')
 $('openAlerts').scrollIntoView({block:'center'})
}
const fields=['target','idleSeconds','motionSeconds','warnScore','shift','conf','restricted']
const toggles=['sound','scanCodes','snapshots']
function applyPreferences(data){
 const local=data.cloudHost||location.protocol==='http:'
 $('saveDefaults').hidden=$('scheduleControls').hidden=!local
 const available=data.defaults!==undefined
 $('dailyPanel').hidden=!available
 $('saveDefaults').disabled=!available
 if(!available)$('defaultsStatus').textContent='Restart Phone.cmd to enable saved settings and daily reports.'
 if(defaultsApplied)return
 defaultsApplied=true
 const o=data.defaults||{}
 if(o.id){
   for(const name of fields)$(name).value=o[name]??''
   for(const name of toggles)$(name).checked=!!o[name]
   for(const name of ['extraProducts','extraLines'])for(const option of $(name).options)option.selected=o[name]?.includes(option.value)
   labels()
 }
 $('scheduleTime').value=data.schedule?.time||'06:00'
 $('scheduleEnabled').checked=!!data.schedule?.enabled
 if(!preference('counterLanguage')&&o.language)changeLanguage(o.language)
}
action('saveDefaults',async()=>{
 const defaults={id:'defaults',language:val('language')}
 for(const name of fields){
   if(!$(name).reportValidity())return
   defaults[name]=val(name)
 }
 for(const name of toggles)defaults[name]=!!$(name).checked
 for(const name of ['extraProducts','extraLines'])defaults[name]=selectedValues(name)
 await post('preferences',defaults)
 $('defaultsStatus').textContent=tr('Settings saved')
})
async function loadDaily(){
 const reports=await api('daily'),root=$('dailyResults')
 root.replaceChildren()
 if(!reports.length)root.textContent=tr('No daily reports yet')
 for(const report of reports.sort((a,b)=>b.day.localeCompare(a.day))){
   const row=document.createElement('div'),caption=document.createElement('span'),download=document.createElement('button')
   caption.textContent=report.day+' · '+report.rows.reduce((n,r)=>n+r[4],0)+' '+tr('sessions')+' · '+report.rows.reduce((n,r)=>n+r[5],0)+' '+tr('counted')
   download.textContent=tr('Export Excel')
   download.onclick=async()=>{
     try{
       const table=[['Date','Shift','Object','Station','Method','Sessions','Sum of final counts','With targets','Targets reached'],...report.rows.map(r=>[report.day,...r])]
       downloadReport(await post('xlsx',table),'Production-'+report.day+'.xlsx')
     }catch(e){$('scheduleStatus').textContent=e.message}
   }
   row.append(caption,download);root.append(row)
 }
}
$('dailyPanel').ontoggle=()=>{if($('dailyPanel').open)loadDaily().catch(e=>$('scheduleStatus').textContent=e.message)}
action('fetchDaily',loadDaily)
action('saveSchedule',async()=>{
 const time=val('scheduleTime'),enabled=!!$('scheduleEnabled').checked
 if(!time)throw Error('Choose the report time.')
 await post('preferences',{id:'schedule',enabled,time})
 $('scheduleStatus').textContent=enabled?tr('Scheduled')+' · '+time:tr('Off')
 await loadDaily()
})

// Operator vocabulary. Keep stored IDs, product names and numeric input unchanged.
const languages=['English','हिन्दी','ગુજરાતી','मराठी']
const vocabulary=new Map()
for(const row of `
Count|गिनती|ગણતરી|मोजणी
Objects|वस्तुएँ|વસ્તુઓ|वस्तू
Stations|स्टेशन|સ્ટેશન|केंद्रे
History|इतिहास|ઇતિહાસ|इतिहास
Ready to count?|गिनती के लिए तैयार हैं?|ગણતરી માટે તૈયાર છો?|मोजणीसाठी तयार आहात?
Camera source|कैमरा स्रोत|કેમેરા સ્રોત|कॅमेरा स्रोत
Add camera|कैमरा जोड़ें|કેમેરા ઉમેરો|कॅमेरा जोडा
Paired camera|जुड़ा कैमरा|જોડાયેલ કેમેરા|जोडलेला कॅमेरा
Use this device|यह डिवाइस इस्तेमाल करें|આ ઉપકરણ વાપરો|हे उपकरण वापरा
Capture and count here|यहीं वीडियो लेकर गिनें|અહીં રેકોર્ડ કરો અને ગણો|इथे चित्रण आणि मोजणी करा
Stream from another phone|दूसरे फ़ोन से वीडियो लें|બીજા ફોનથી વિડિયો લો|दुसऱ्या फोनवरून व्हिडिओ घ्या
Photo or video|फ़ोटो या वीडियो|ફોટો અથવા વિડિયો|फोटो किंवा व्हिडिओ
Analyze a saved file|सहेजी गई फ़ाइल जाँचें|સાચવેલી ફાઇલ તપાસો|जतन केलेली फाइल तपासा
Start counting →|गिनती शुरू करें →|ગણતરી શરૂ કરો →|मोजणी सुरू करा →
Selected setup|चुनी हुई सेटिंग|પસંદ કરેલું સેટઅપ|निवडलेली मांडणी
Try a sample photo|नमूना फ़ोटो आज़माएँ|નમૂનાનો ફોટો અજમાવો|नमुना फोटो वापरा
Full phone app|पूरा फ़ोन ऐप|સંપૂર્ણ ફોન ઍપ|संपूर्ण फोन अ‍ॅप
Station monitor|स्टेशन निगरानी|સ્ટેશન દેખરેખ|केंद्र निरीक्षण
Test phone stream|फ़ोन वीडियो जाँचें|ફોનનો વિડિયો તપાસો|फोन व्हिडिओ तपासा
Disconnect camera|कैमरा हटाएँ|કેમેરા છોડો|कॅमेरा डिस्कनेक्ट करा
Pair camera|कैमरा जोड़ें|કેમેરા જોડો|कॅमेरा जोडा
4-digit pairing code|चार अंकों का कोड|ચાર અંકનો કોડ|चार अंकी कोड
Create a profile|प्रोफ़ाइल बनाएँ|પ્રોફાઇલ બનાવો|प्रोफाइल तयार करा
Add object|वस्तु जोड़ें|વસ્તુ ઉમેરો|वस्तू जोडा
Add station|स्टेशन जोड़ें|સ્ટેશન ઉમેરો|केंद्र जोडा
Recent sessions|हाल के सत्र|તાજેતરના સત્રો|अलीकडील सत्रे
Saved sessions|सहेजे गए सत्र|સાચવેલ સત્રો|जतन केलेली सत्रे
Saved objects|सहेजी गई वस्तुएँ|સાચવેલી વસ્તુઓ|जतन केलेल्या वस्तू
Custom objects|अपनी वस्तुएँ|તમારી વસ્તુઓ|तुमच्या वस्तू
Counting stations|गिनती स्टेशन|ગણતરી સ્ટેશનો|मोजणी केंद्रे
View all|सभी देखें|બધા જુઓ|सर्व पहा
New session|नया सत्र|નવું સત્ર|नवीन सत्र
Session setup|सत्र सेटिंग|સત્ર સેટિંગ|सत्र सेटिंग
Start session|सत्र शुरू करें|સત્ર શરૂ કરો|सत्र सुरू करा
Return to session|सत्र पर लौटें|સત્ર પર પાછા જાઓ|सत्रात परत जा
Live counting|लाइव गिनती|લાઇવ ગણતરી|थेट मोजणी
Source|स्रोत|સ્રોત|स्रोत
Camera|कैमरा|કેમેરા|कॅमेरा
Device camera|डिवाइस कैमरा|ઉપકરણનો કેમેરા|उपकरणाचा कॅमेरा
Paired phone|जुड़ा फ़ोन|જોડાયેલ ફોન|जोडलेला फोन
Send camera to PC|पीसी को वीडियो भेजें|પીસીને વિડિયો મોકલો|पीसीवर व्हिडिओ पाठवा
Object|वस्तु|વસ્તુ|वस्तू
Station|स्टेशन|સ્ટેશન|केंद्र
New object|नई वस्तु|નવી વસ્તુ|नवीन वस्तू
Batch|बैच|બેચ|बॅच
Target|लक्ष्य|લક્ષ્ય|लक्ष्य
Confidence|विश्वास स्तर|વિશ્વાસ સ્તર|विश्वास पातळी
Production options|उत्पादन विकल्प|ઉત્પાદન વિકલ્પો|उत्पादन पर्याय
Smart Mode|स्मार्ट मोड|સ્માર્ટ મોડ|स्मार्ट मोड
Saved & built-in|सहेजे हुए और डिफ़ॉल्ट|સાચવેલ અને મૂળ|जतन केलेले व अंगभूत
What should we count?|क्या गिनना है?|શું ગણવું છે?|काय मोजायचे?
Camera settings|कैमरा सेटिंग|કેમેરા સેટિંગ|कॅमेरा सेटिंग
Profiles and recent sessions|प्रोफ़ाइल और हाल के सत्र|પ્રોફાઇલ અને તાજેતરના સત્રો|प्रोफाइल आणि अलीकडील सत्रे
Verify count|गिनती जाँचें|ગણતરી તપાસો|मोजणी तपासा
Products and zones|उत्पाद और क्षेत्र|ઉત્પાદનો અને વિસ્તાર|उत्पादने आणि क्षेत्रे
Additional products|अन्य उत्पाद|અન્ય ઉત્પાદનો|इतर उत्पादने
Additional lines and areas|अन्य रेखाएँ और क्षेत्र|વધારાની રેખાઓ અને વિસ્તાર|इतर रेषा व क्षेत्रे
Shift name|शिफ्ट का नाम|પાળીનું નામ|पाळीचे नाव
Operator|ऑपरेटर|ઑપરેટર|ऑपरेटर
Alerts|चेतावनियाँ|ચેતવણીઓ|सूचना
Stoppage warning after seconds without an increase|गिनती न बढ़ने पर चेतावनी (सेकंड)|ગણતરી ન વધે તો ચેતવણી (સેકન્ડ)|मोजणी वाढली नाही तर सूचना (सेकंद)
Set your target to receive alerts when it is reached and exceeded. Leave blank to disable both.|लक्ष्य पूरा होने और पार होने पर सूचना के लिए लक्ष्य भरें। दोनों बंद करने के लिए खाली छोड़ें।|લક્ષ્ય પૂરું થાય અને વટાવે ત્યારે સૂચના માટે લક્ષ્ય ભરો. બંને બંધ રાખવા ખાલી છોડો.|लक्ष्य गाठल्यावर आणि ओलांडल्यावर सूचना मिळवण्यासाठी लक्ष्य भरा. दोन्ही बंद ठेवण्यासाठी रिकामे सोडा.
Blank or zero disables the warning. Choose a score above the detection threshold.|खाली या शून्य रखने पर चेतावनी बंद होगी। पहचान सीमा से अधिक अंक चुनें।|ખાલી કે શૂન્ય રાખવાથી ચેતવણી બંધ થાય છે. ઓળખ મર્યાદા કરતાં વધુ ગુણ પસંદ કરો.|रिकामे किंवा शून्य ठेवल्यास सूचना बंद होईल. ओळख मर्यादेपेक्षा जास्त गुण निवडा.
Read QR and supported retail barcodes|QR और समर्थित बारकोड पढ़ें|QR અને સમર્થિત બારકોડ વાંચો|QR आणि समर्थित बारकोड वाचा
Save up to six event images per session|प्रति सत्र अधिकतम छह तस्वीरें सहेजें|સત્ર દીઠ છ સુધીના ફોટા સાચવો|प्रत्येक सत्रात सहा पर्यंत फोटो जतन करा
Use a saved rectangular station. A person’s feet inside this area trigger an alert. This is an advisory check only.|सहेजा हुआ आयताकार क्षेत्र चुनें। व्यक्ति के पैर अंदर दिखने पर सूचना मिलेगी। यह केवल सहायक जाँच है।|સાચવેલ લંબચોરસ વિસ્તાર પસંદ કરો. વ્યક્તિના પગ અંદર દેખાય ત્યારે સૂચના મળશે. આ ફક્ત સહાયક તપાસ છે.|जतन केलेले आयताकृती क्षेत्र निवडा. व्यक्तीचे पाय आत दिसल्यास सूचना मिळेल. ही फक्त पूरक तपासणी आहे.
All sessions|सभी सत्र|બધા સત્રો|सर्व सत्रे
Target status|लक्ष्य की स्थिति|લક્ષ્યની સ્થિતિ|लक्ष्याची स्थिती
Automatic count|स्वचालित गिनती|આપોઆપ ગણતરી|स्वयंचलित मोजणी
Reset filters|फ़िल्टर हटाएँ|ફિલ્ટર દૂર કરો|फिल्टर काढा
Export CSV|CSV डाउनलोड करें|CSV ડાઉનલોડ કરો|CSV डाउनलोड करा
Scheduled|निर्धारित|નિર્ધારિત|नियोजित
No daily reports yet|अभी कोई दैनिक रिपोर्ट नहीं|હજુ કોઈ દૈનિક અહેવાલ નથી|अजून दैनिक अहवाल नाही
sessions|सत्र|સત્રો|सत्रे
counted|गिने गए|ગણ્યા|मोजले
No motion (seconds)|कोई हलचल नहीं (सेकंड)|હલનચલન નથી (સેકન્ડ)|हालचाल नाही (सेकंद)
Low score below (%)|कम स्कोर की सीमा (%)|ઓછા સ્કોરની મર્યાદા (%)|कमी गुणांची मर्यादा (%)
Restricted area|प्रतिबंधित क्षेत्र|પ્રતિબંધિત વિસ્તાર|प्रतिबंधित क्षेत्र
Off|बंद|બંધ|बंद
Line|रेखा|રેખા|रेषा
Area|क्षेत्र|વિસ્તાર|क्षेत्र
Play alert sound|चेतावनी की ध्वनि बजाएँ|ચેતવણીનો અવાજ વગાડો|सूचनेचा आवाज वाजवा
Save production defaults|उत्पादन सेटिंग सहेजें|ઉત્પાદન સેટિંગ સાચવો|उत्पादन सेटिंग जतन करा
Settings saved|सेटिंग सहेजी गई|સેટિંગ સાચવી|सेटिंग जतन केली
Acknowledge|पुष्टि करें|સ્વીકારો|नोंद घ्या
Acknowledged|पुष्टि की गई|સ્વીકાર્યું|नोंद घेतली
Unacknowledged|पुष्टि बाकी|સ્વીકાર બાકી|नोंद बाकी
Over target|लक्ष्य से अधिक|લક્ષ્ય કરતાં વધુ|लक्ष्यापेक्षा अधिक
Target reached|लक्ष्य पूरा हुआ|લક્ષ્ય પ્રાપ્ત થયું|लक्ष्य गाठले
Person in restricted area|प्रतिबंधित क्षेत्र में व्यक्ति|પ્રતિબંધિત વિસ્તારમાં વ્યક્તિ|प्रतिबंधित क्षेत्रात व्यक्ती
Low recognition score|पहचान का स्कोर कम|ઓળખનો સ્કોર ઓછો|ओळख गुण कमी
Camera feed interrupted|कैमरा वीडियो बाधित|કેમેરાનો વિડિયો અટક્યો|कॅमेरा व्हिडिओ थांबला
Camera reconnected|कैमरा फिर से जुड़ा|કેમેરા ફરી જોડાયો|कॅमेरा पुन्हा जोडला
No movement|कोई हलचल नहीं|હલનચલન નથી|हालचाल नाही
No increase for|गिनती नहीं बढ़ी|ગણતરી વધી નથી|मोजणी वाढली नाही
Connected|जुड़ा हुआ|જોડાયેલ|जोडलेले
Disconnected|संपर्क टूटा|સંપર્ક તૂટ્યો|संपर्क तुटला
Waiting|प्रतीक्षा|રાહ જુઓ|प्रतीक्षा
File|फ़ाइल|ફાઇલ|फाइल
Ready|तैयार|તૈયાર|तयार
Live|लाइव|લાઇવ|थेट
Pause|रोकें|થોભો|थांबवा
Paused|रुका हुआ|થોભાવ્યું|थांबले
Resume|फिर शुरू करें|ફરી શરૂ કરો|पुन्हा सुरू करा
Finish & save|समाप्त कर सहेजें|પૂર્ણ કરીને સાચવો|पूर्ण करून जतन करा
Verified count|सत्यापित संख्या|ચકાસેલ ગણતરી|पडताळलेली मोजणी
Adjust|सुधारें|સુધારો|दुरुस्ती
Finish session?|सत्र समाप्त करें?|સત્ર પૂરું કરો?|सत्र पूर्ण करायचे?
Save session|सत्र सहेजें|સત્ર સાચવો|सत्र जतन करा
Session history|सत्र इतिहास|સત્ર ઇતિહાસ|सत्र इतिहास
Production overview|उत्पादन सारांश|ઉત્પાદન સારાંશ|उत्पादन सारांश
Filter by shift|शिफ्ट से छाँटें|પાળી પ્રમાણે શોધો|पाळीनुसार शोधा
Daily reports|दैनिक रिपोर्ट|દૈનિક અહેવાલ|दैनिक अहवाल
Generate daily summary|दैनिक सारांश बनाएँ|દૈનિક સારાંશ બનાવો|दैनिक सारांश तयार करा
Report time|रिपोर्ट का समय|અહેવાલનો સમય|अहवालाची वेळ
Save schedule|समय सहेजें|સમય સાચવો|वेळ जतन करा
Refresh reports|रिपोर्ट अपडेट करें|અહેવાલ તાજા કરો|अहवाल अद्ययावत करा
Export Excel|एक्सेल डाउनलोड करें|એક્સેલ ડાઉનલોડ કરો|एक्सेल डाउनलोड करा
Print / PDF|प्रिंट / PDF|પ્રિન્ટ / PDF|प्रिंट / PDF
Backup and restore|बैकअप और पुनर्स्थापना|બેકઅપ અને પુનઃસ્થાપન|बॅकअप आणि पुनर्संचय
Download backup|बैकअप डाउनलोड करें|બેકઅપ ડાઉનલોડ કરો|बॅकअप डाउनलोड करा
Restore missing items|गुम रिकॉर्ड वापस लाएँ|ખૂટતી નોંધો પાછી લાવો|गहाळ नोंदी पुन्हा मिळवा
Refresh|अपडेट करें|તાજું કરો|अद्ययावत करा
Close|बंद करें|બંધ કરો|बंद करा
Cancel|रद्द करें|રદ કરો|रद्द करा
Back|वापस|પાછા|मागे
‹ Back|‹ वापस|‹ પાછા|‹ मागे
Next|अगला|આગળ|पुढील
Previous|पिछला|પાછલું|मागील
Continuous counting|निरंतर गिनती|સતત ગણતરી|सतत मोजणी
Instant counting|तुरंत गिनती|તાત્કાલિક ગણતરી|त्वरित मोजणी
Save station|स्टेशन सहेजें|સ્ટેશન સાચવો|केंद्र जतन करा
Save object|वस्तु सहेजें|વસ્તુ સાચવો|वस्तू जतन करा
`.trim().split('\n')){
 const entry=row.trim().split('|')
 vocabulary.set(entry[0],entry)
}
let language=0
function tr(text){return vocabulary.get(text)?.[language]||text}
function localAlert(text){
 if(!language)return text
 for(const word of ['Target reached','Over target','Person in restricted area','Camera feed interrupted','Camera reconnected','No movement','Low recognition score','No increase for']){
   if(text.startsWith(word))return tr(word)+text.slice(word.length)
 }
 return tr(text)
}
const originalNodes=new WeakMap()
function translateNode(node){
 if(node.nodeType!==3||!node.parentElement)return
 const text=node.data.trim()
 if(!text)return
 let original=originalNodes.get(node)
 if(!original||!vocabulary.get(original)?.includes(text))original=text
 if(!vocabulary.has(original))return
 originalNodes.set(node,original)
 const translated=tr(original)
 if(translated!==text)node.data=node.data.replace(text,translated)
}
function changeLanguage(value){
 language=Math.max(0,languages.indexOf(value))
 $('language').selectedIndex=language
 if(!document.documentElement)return
 document.documentElement.lang=['en','hi','gu','mr'][language]
 for(const item of document.querySelectorAll('header button,nav button,h2,h3,summary,label,button,button b,button span,.formHint,#pageTitle,#status,#remoteTitle,#sourceSummary,#source option,#targetFilter option,#auditFilter option')){
   if(item.closest('#records,#recent,#items,#drafts,#stationFeed,#dailyResults,#openAlerts,#evidence'))continue
   if(item.tagName==='OPTION'&&!item.hasAttribute('value'))item.value=item.textContent
   for(const node of item.childNodes)translateNode(node)
 }
 if(run)renderAlerts()
}
$('language').onchange=()=>{
 try{localStorage.counterLanguage=val('language')}catch{}
 changeLanguage(val('language'))
}
changeLanguage(preference('counterLanguage')||'English')
if(window.MutationObserver){
 const observer=new MutationObserver(records=>{
   if(!language)return
   for(const record of records)for(const node of record.addedNodes)translateNode(node)
 })
 for(const id of ['begin','pageTitle','status','start','finish','remoteTitle','sourceSummary','libraryTitle','stationTitle','objTitle'])observer.observe($(id),{childList:true})
}
