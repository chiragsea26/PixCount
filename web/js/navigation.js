'use strict'
const pages={home:'Count',objects:'Objects',stations:'Stations',history:'History',setup:'New session',live:'Live counting',object:'Object profile',station:'Station profile'}
let page='home',detailId='',ready=false
const directions=['Left to right','Right to left','Top to bottom','Bottom to top','Both directions']
function stationDescription(s){
 if(s.mode)return 'Continuous · '+directions[s.direction]
 return s.entries?'Rectangle · Count each arrival':'Instant · Objects inside rectangle'
}
function rowButton(name,info,click){
 const b=document.createElement('button'),title=document.createElement('b'),extra=document.createElement('span')
 title.textContent=name;extra.textContent=info;b.className='listEntry';b.append(title,extra);b.onclick=click
 return b
}
function goPage(target,id='',record=true){
 if(target==='live'&&!running)target='home'
 if(target==='setup'&&running)target='live'
 if(record&&(target!==page||id!==detailId))history.pushState({target,id},'')
 page=target;detailId=id
 renderPage();window.scrollTo(0,0)
}
function sessionOpened(){
 if(val('object')!=='custom/demo-rings'){
   try{localStorage.lastObject=val('object');localStorage.lastStation=val('station')}
   catch{console.warn('Browser could not remember the last setup.')}
 }
 goPage('live')
}
function sessionClosed(){
 goPage(sessionId&&records[0]?.[14]===sessionId?'history':'setup');sessionId=null
}
function setupDrawing(){
 const selected=stations[$('station').selectedIndex]
 if(!selected)return
 const c=$('setupDrawing').getContext('2d')
 grid(c,720,320);paintRegion(c,720,320,region,$('mode').selectedIndex,$('direction').selectedIndex,true)
 for(const id of selectedValues('extraLines')){
   const extra=stations.find(s=>s.id===id)
   if(extra&&extra.id!==selected.id)paintRegion(c,720,320,geometry(extra),extra.mode,extra.direction)
 }
 const restricted=stations.find(s=>s.id===val('restricted')&&!s.mode)
 if(restricted)paintRestricted(c,720,320,restricted)
 $('previewTitle').textContent=stationDescription(selected)
}
$('setupDrawing').onclick=()=>{if(!running)$('edit').click()}
$('extraLines').onchange=$('restricted').onchange=setupDrawing
let expandedStage=null,overlayTimer
function updateOverlay(){
 $('screenCount').textContent=source===3?'Sharing':$('count').textContent+' '+$('goal').textContent
 $('screenStatus').textContent=[$('status').textContent,$('note').textContent||$('alertText').textContent].filter(Boolean).join(' · ')
 $('screenPause').textContent=$('start').textContent
 $('screenPause').hidden=$('start').hidden
}
function closeStage(){
 if(!expandedStage)return
 const stage=expandedStage
 expandedStage=null
 clearInterval(overlayTimer)
 stage.removeAttribute('data-expanded')
 $('liveOverlay').hidden=true
 $('expandPhone').textContent=$('expandLive').textContent='⛶ Full screen'
 if(document.fullscreenElement===stage)document.exitFullscreen().catch(()=>{})
}
function expandStage(stage,button){
 if(expandedStage)return closeStage()
 expandedStage=stage
 stage.setAttribute('data-expanded','yes')
 button.textContent='✕ Exit full screen'
 if(stage===$('liveStage')){
   $('liveOverlay').hidden=false
   updateOverlay()
   overlayTimer=setInterval(updateOverlay,250)
 }else cameraStatus()
 stage.requestFullscreen?.().catch(()=>{})
}
$('expandPhone').onclick=()=>expandStage($('previewStage'),$('expandPhone'))
$('expandLive').onclick=()=>expandStage($('liveStage'),$('expandLive'))
$('screenPause').onclick=()=>$('start').click()
document.addEventListener?.('fullscreenchange',()=>{if(!document.fullscreenElement)closeStage()})
document.addEventListener?.('keydown',e=>{if(e.key==='Escape')closeStage()})
function renderPage(){
 if(expandedStage&&page!==(expandedStage===$('liveStage')?'live':'home'))closeStage()
 $('expandLive').hidden=page!=='live'
 const active=page==='object'?'objects':page==='station'?'stations':['live','setup'].includes(page)?'home':page
 for(const [key,id] of Object.entries({home:'navHome',objects:'navObjects',stations:'navStations',history:'navHistory'})){
   $(id).setAttribute('aria-current',active===key?'page':'false')
 }
 $('crumb').hidden=active===page&&!running
 $('pageTitle').textContent=pages[page]
 $('back').hidden=page==='home'
 $('returnLive').hidden=!running||page==='live'
 $('homePage').hidden=page!=='home'
 if(page!=='home')$('monitorStations').open=false
 if(page==='home'&&ready&&!running)cameraChoice($('source').selectedIndex)
 $('cameraCard').hidden=running||!ready
 $('monitorPage').hidden=!['live','setup'].includes(page)
 $('monitorPage').className=page==='live'?'wide':''
 $('setupPage').hidden=page!=='setup'
 $('productionLive').hidden=page!=='live'||source===3
 $('accuracyPanel').hidden=page!=='live'||source===3
 $('historyPage').hidden=page!=='history'
 $('library').hidden=!['objects','stations'].includes(page)
 $('profile').hidden=!['object','station'].includes(page)
 $('liveDetails').textContent=running?[textOf('object'),textOf('station'),val('batch'),val('source')].filter(Boolean).join(' · '):''
 $('begin').disabled=$('trySample').disabled=!ready
 $('trySample').hidden=running
 $('begin').textContent=running?'Return to session':'Start counting →'
 $('overview').textContent=running?'Session in progress · '+textOf('object'):ready?'Selected setup · '+textOf('object')+' / '+textOf('station'):'Connecting…'
 $('setupInfo').textContent=ready?textOf('object')+' · '+textOf('station'):'Loading profiles…'
 $('sourceSummary').textContent=running?'Session in progress':ready?val('source'):'Connecting'
 recoveryList()
 $('sessionStat').textContent=records.length
 $('objectStat').textContent=profiles.filter(p=>p.id!=='demo-rings').length
 $('stationStat').textContent=stations.length
 for(const id of ['newObject','newStation','addItem','editItem','useItem'])$(id).disabled=running||!ready
 $('recent').replaceChildren(...records.slice(0,2).map(r=>rowButton(r[2]+' · '+r[8],r[3]+' · '+new Date(r[1]).toLocaleDateString(),()=>report(r))))
 if(!records.length)$('recent').textContent='No completed sessions yet.'
 if(page==='setup')setupDrawing()
 if(!$('library').hidden)libraryList()
 if(!$('profile').hidden)detailView()
}
function libraryList(){
 const isStation=page==='stations'
 $('libraryTitle').textContent=isStation?'Counting stations':'Saved objects'
 $('addItem').textContent=isStation?'+ Add station':'+ Add object'
 const filter=val('filter').trim().toLowerCase()
 const items=isStation?stations.map(s=>[s.name,stationDescription(s),s.id]):
   [...profiles.map(p=>[p.name,p.refs.length+' reference samples','custom/'+p.id]),...catalog.map((name,i)=>[name,'YOLO · built in','detect/'+i])]
 $('items').replaceChildren(...items.filter(([name])=>name.toLowerCase().includes(filter)).map(([name,description,id])=>rowButton(name,description,()=>goPage(isStation?'station':'object',id))))
 if(!$('items').children.length)$('items').textContent='No matching profiles.'
}
function detailView(){
 const isStation=page==='station'
 const st=stations.find(s=>s.id===detailId)
 const obj=profiles.find(p=>'custom/'+p.id===detailId)
 $('diagram').hidden=!isStation;$('gallery').replaceChildren()
 $('editItem').hidden=!isStation&&!obj
 $('training').hidden=!obj||running
 if(obj){
   $('negative').value='';$('clearNegative').checked=false
   $('angles').value=String(obj.angles||0);$('dense').checked=!!obj.dense
   $('trained').textContent=obj.negative?.length?'Trained with '+obj.negative.length+' negative examples':'Template matching only'
 }
 if(isStation){
   if(!st)return goPage('stations')
   $('detailName').textContent=st.name;$('description').textContent=stationDescription(st)
   const c=$('diagram').getContext('2d')
   grid(c,800,440);paintRegion(c,800,440,geometry(st),st.mode,st.direction,true)
   $('editItem').textContent='Edit station';$('editItem').onclick=()=>wizard(st)
 }else{
   $('detailName').textContent=obj?.name||catalog[+detailId.split('/')[1]]
   $('description').textContent=obj?obj.refs.length+' reference samples · '+obj.conf+'% match threshold':'Built-in YOLO object category'
   for(const ref of obj?.refs||[]){const img=new Image();img.src=ref;img.alt='Saved reference';$('gallery').append(img)}
   $('editItem').textContent='Edit samples';$('editItem').onclick=()=>calibrate(obj)
 }
 $('useItem').onclick=()=>{
   if(isStation){$('station').value=detailId;station()}
   else{$('object').value=detailId;selectObject()}
   goPage('setup')
 }
}
for(const [id,target] of Object.entries({sessionCard:'history',objectCard:'objects',stationCard:'stations',navHome:'home',navObjects:'objects',navStations:'stations',navHistory:'history',allHistory:'history',begin:'setup',returnLive:'live'})){
 $(id).onclick=()=>{$('filter').value='';goPage(target)}
}
$('back').onclick=()=>goPage(page==='object'?'objects':page==='station'?'stations':'home')
window.onpopstate=e=>{
 const open=document.querySelector('dialog[open]')
 if(open)open.close()
 goPage(e.state?.target||'home',e.state?.id||'',false)
}
$('filter').oninput=libraryList
$('trySample').onclick=()=>$('demo').click()
$('newObject').onclick=()=>calibrate()
$('newStation').onclick=()=>wizard()
$('addItem').onclick=()=>page==='stations'?wizard():calibrate()
$('save').onclick=()=>wizard()
$('edit').onclick=()=>wizard(stations[$('station').selectedIndex])

const pad=$('drawing'),pen=pad.getContext('2d')
let draft,step,anchor,background,undoStack=[],captureId=0,dragging
function grid(c,w,h){
 c.fillStyle='#153438';c.fillRect(0,0,w,h)
 c.fillStyle='#244649'
 for(let x=0;x<w;x+=w/16)c.fillRect(x,0,1,h)
 for(let y=0;y<h;y+=h/9)c.fillRect(0,y,w,1)
}
function redraw(){
 if(background)pen.drawImage(background,0,0)
 else grid(pen,pad.width,pad.height)
 paintRegion(pen,pad.width,pad.height,draft.region,draft.mode,draft.direction,true)
 $('undoZone').disabled=!undoStack.length
}
function valid(r,mode){
 const dx=Math.abs(r[2]-r[0]),dy=Math.abs(r[3]-r[1])
 return (mode?Math.max(dx,dy):Math.min(dx,dy))>=.02
}
function updateDirection(){
 const [x,y,a,b]=pixels(draft.region,pad.width,pad.height)
 const allowed=Math.abs(b-y)>=Math.abs(a-x)?[0,1,4]:[2,3,4]
 if(draft.mode&&!allowed.includes(draft.direction))draft.direction=allowed[0]
 $('flow').replaceChildren(...allowed.map(i=>new Option(directions[i],String(i))))
 $('flow').value=String(draft.direction)
}
function wizard(saved){
 if(running)return
 draft=saved?{...saved,region:geometry(saved)}:{id:uuid(),name:'',mode:1,line:50,direction:0,region:[.5,0,.5,1]}
 anchor=null;undoStack=[];background=null;pad.width=800;pad.height=450
 $('stationName').value=draft.name
 $('areaRule').selectedIndex=draft.entries?1:0
 $('phoneFrame').hidden=$('source').options.length<3
 $('stationForm').showModal()
 wizardPage(1)
}
function wizardPage(n){
 step=n
 $('stationError').textContent=''
 $('stepLabel').textContent='STATION · '+n+' / 3'
 $('stationTitle').textContent=n===1?'How should we count?':n===2?draft.mode?'Set counting line':'Set counting area':'Save station'
 $('chooseMethod').hidden=n!==1;$('drawStep').hidden=n===1
 $('previewTools').hidden=$('drawTools').hidden=$('drawingHint').hidden=n!==2
 $('nameStep').hidden=$('commitStation').hidden=n!==3;$('nextStep').hidden=n===3
 $('nextStep').textContent=n===1?'Configure station →':'Continue →'
 $('chooseLine').setAttribute('aria-pressed',String(!!draft.mode))
 $('chooseBox').setAttribute('aria-pressed',String(!draft.mode))
 $('flowLabel').hidden=!draft.mode;$('areaLabel').hidden=!!draft.mode
 $('drawingHint').textContent='Choose a frame above or use the grid. '+(draft.mode?'Drag between two endpoints. The arrow shows which way to cross.':'Drag between opposite corners. The center of the object must be inside.')
 $('stationForm').scrollTop=0
 if(n>=2){updateDirection();redraw()}
 $('summary').textContent=stationDescription(draft)
 if(n===2&&!background){
   if($('source').selectedIndex===1&&$('file').files[0])loadFile($('file').files[0])
   if($('source').selectedIndex===2)capture('phone')
 }
}
function method(mode){
 if(draft.mode!==mode){
   draft.mode=mode;draft.region=mode?[.5,0,.5,1]:[.1,.1,.9,.9]
   draft.direction=0;draft.entries=false;$('areaRule').selectedIndex=0;undoStack=[]
 }
 wizardPage(1)
}
$('chooseLine').onclick=()=>method(1)
$('chooseBox').onclick=()=>method(0)
$('stepBack').onclick=()=>step===1?$('stationForm').close():wizardPage(step-1)
$('nextStep').onclick=()=>{
 if(!valid(draft.region,draft.mode))return $('stationError').textContent='Draw a larger shape.'
 wizardPage(step+1)
}
$('flow').onchange=()=>{draft.direction=+val('flow');redraw()}
$('areaRule').onchange=()=>draft.entries=!!$('areaRule').selectedIndex
function changeShape(r){
 undoStack.push({region:draft.region,direction:draft.direction})
 draft.region=r;updateDirection();redraw()
}
$('resetZone').onclick=()=>changeShape(draft.mode?[.5,0,.5,1]:[0,0,1,1])
$('undoZone').onclick=()=>{
 if(!undoStack.length)return
 Object.assign(draft,undoStack.pop());updateDirection();redraw()
}
function relative(e){
 const r=pad.getBoundingClientRect()
 return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(v=>Math.max(0,Math.min(1,v)))
}
pad.onpointerdown=e=>{
 if(step!==2||anchor||e.isPrimary===false)return
 pad.setPointerCapture(e.pointerId)
 const pt=relative(e),r=draft.region
 const bounds=pad.getBoundingClientRect()
 const near=(x,y)=>Math.hypot((x-pt[0])*bounds.width,(y-pt[1])*bounds.height)<18
 anchor=near(r[0],r[1])?r.slice(2):near(r[2],r[3])?r.slice(0,2):
   !draft.mode&&near(r[0],r[3])?[r[2],r[1]]:!draft.mode&&near(r[2],r[1])?[r[0],r[3]]:pt
 dragging={region:r,direction:draft.direction,id:e.pointerId}
}
pad.onpointermove=e=>{
 if(!anchor||dragging.id!==e.pointerId)return
 draft.region=[...anchor,...relative(e)];updateDirection();redraw()
}
pad.onpointerup=e=>{
 if(!anchor||dragging.id!==e.pointerId)return
 pad.onpointermove(e)
 if(valid(draft.region,draft.mode)){
   undoStack.push({region:dragging.region,direction:dragging.direction})
   $('stationError').textContent=''
 }else{
   draft.region=dragging.region;draft.direction=dragging.direction
   $('stationError').textContent='Drag farther to draw a line or rectangle.'
 }
 anchor=null;updateDirection();redraw()
}
pad.onpointercancel=()=>{
 if(anchor){draft.region=dragging.region;draft.direction=dragging.direction;anchor=null;updateDirection();redraw()}
}
function freeze(img,id){
 if(id!==captureId||!$('stationForm').open)return
 const w=img.videoWidth||img.naturalWidth,h=img.videoHeight||img.naturalHeight,k=900/Math.max(w,h)
 background=document.createElement('canvas')
 background.width=pad.width=w*k;background.height=pad.height=h*k
 background.getContext('2d').drawImage(img,0,0,pad.width,pad.height)
 updateDirection();redraw();$('stationError').textContent=''
}
async function loadFile(file){
 if(!file)return
 const id=++captureId,url=URL.createObjectURL(file)
 try{
   if(file.type.startsWith('image'))freeze(await imageOf(url),id)
   else{
     const v=document.createElement('video');v.muted=true;v.playsInline=true;v.src=url
     await v.play();v.pause();freeze(v,id)
   }
 }catch{$('stationError').textContent='Could not read the selected file.'}
 finally{URL.revokeObjectURL(url)}
}
async function capture(type){
 const id=++captureId
 $('stationError').textContent='Loading frame…'
 let media
 try{
   if(type==='camera'){
     media=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:960}}})
     const v=document.createElement('video');v.muted=true;v.playsInline=true;v.srcObject=media
     await v.play();await new Promise(r=>setTimeout(r,500));freeze(v,id);if(id===captureId){$('source').selectedIndex=0;labels()}
   }else{
     const data=await api(type==='phone'?'latest':'sample')
     if(!data.photo&&!data.image)throw Error('Start sharing from your phone first.')
     freeze(await imageOf(data.photo||'data:image/jpeg;base64,'+data.image),id)
     if(id===captureId&&type==='phone'){$('source').selectedIndex=2;labels()}
   }
 }catch(e){if(id===captureId)$('stationError').textContent=e.message}
 finally{media?.getTracks().forEach(t=>t.stop())}
}
$('cameraFrame').onclick=()=>capture('camera')
$('phoneFrame').onclick=()=>capture('phone')
$('sampleFrame').onclick=()=>capture('sample')
$('loadFrame').onclick=()=>$('frameFile').click()
$('frameFile').onchange=()=>{
 const file=$('frameFile').files[0]
 if(!file)return
 $('file').files=$('frameFile').files;$('source').selectedIndex=1;labels()
 loadFile(file)
}
$('stationForm').onclose=()=>{captureId++;background=null;anchor=null}
action('commitStation',async()=>{
 const name=val('stationName').trim()
 if(!name||stations.some(s=>s.id!==draft.id&&s.name.toLowerCase()===name.toLowerCase()))throw Error('Enter a unique station name.')
 await post('stations',{...draft,name})
 await reloadData(val('object'),draft.id)
 $('stationForm').close();goPage('setup')
})
// Older servers build client.js from a fixed module list, even after an update.
if(typeof recoveryList!=='function'||typeof readRuns!=='function'){
 showReconnect('This tab is connected to an older counter service. Close its console and use the new tab opened by Phone.cmd.')
 $('retryAccess').onclick=()=>location.reload()
 return
}
history.replaceState({target:'home'},'')
renderPage()
const lastObject=preference('lastObject')
function showReconnect(message){
 $('reconnect').hidden=false
 if(cloudDashboard){
   $('accessHelp').textContent=message||'Your Pix Count session ended. Sign in again to continue.'
   $('retryAccess').textContent='Reload dashboard'
   $('retryAccess').disabled=false
   $('retryAccess').onclick=()=>location.reload()
   return
 }
 $('accessHelp').textContent=message||(location.protocol==='https:'
   ?'On the PC, open Full phone app and scan the current QR. For camera-only mode, scan Add camera instead.'
   :'In the Phone.cmd window showing PC counter ready, press Enter to open a connected dashboard. If that message is missing, start the updated Phone.cmd.')
 $('retryAccess').disabled=false
}
async function initialize(){
 $('retryAccess').disabled=true
 try{
   await reloadData(lastObject==='custom/demo-rings'?'detect/0':lastObject,preference('lastStation'))
   ready=true
   cameraChoice($('source').selectedIndex)
   renderPage()
 }catch(e){
   if(!e.message.startsWith('Access ended'))showReconnect(e.name==='TypeError'||e.name==='AbortError'?'Could not reach the counter. Keep the launcher running and check your connection.':e.message)
   $('overview').textContent=$('status').textContent='Waiting for connection'
 }
}
$('retryAccess').onclick=()=>{key=location.hash.slice(1).trim()||tabAccess();initialize()}
window.onhashchange=()=>{
 if(!running&&location.hash.length>1&&location.hash.slice(1)!==key)location.reload()
}
initialize()

// A restart is different from a temporary network failure. Preserve the
// checkpoint, release the camera and retire only this counter page.
async function watchLauncher(){
 let restart=false
 try{
   const response=await request('lifecycle',null,key)
   if(response.ok)restart=(await response.json()).stopping
 }catch{}
 if(!restart){setTimeout(watchLauncher,1000);return}
 clearTimeout(cameraTimer);cameraVersion++;cameraPaired=false
 if(running&&!paused)pause()
 stream?.getTracks().forEach(track=>track.stop())
 document.querySelectorAll('dialog[open]').forEach(dialog=>dialog.close())
 $('connect').hidden=true
 showReconnect('The counter is restarting. Use the new dashboard window.')
 $('retryAccess').hidden=true
 await writeChain
 window.onbeforeunload=null
 if(window.opener)window.close()
}
if(window.addEventListener)setTimeout(watchLauncher,1000)

