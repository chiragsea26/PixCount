'use strict'
const textOf=id=>$(id).selectedOptions[0]?.textContent||''
const post=(path,obj)=>api(path,JSON.stringify(obj))
const action=(id,fn)=>$(id).onclick=async()=>{
 $(id).disabled=true
 try{await fn()}catch(e){alert(e.message)}
 finally{$(id).disabled=false}
}
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close())
let sending=false,outbox=[],senderBusy=false
async function transmit(){
 if(sending)return
 sending=true
 while(outbox.length){
   try{
     const item=outbox[0],answer=await api('send/'+item.id,item.blob)
     if(answer.retry){$('status').textContent='Waiting for PC · '+outbox.length;await new Promise(r=>setTimeout(r,180));continue}
     senderBusy=answer.depth>=2
     outbox.shift()
     if(!paused)$('status').textContent='Sharing'
   }catch(e){
     if(e.message.startsWith('Access ended')){
       outbox=[];stop();$('note').textContent=e.message;break
     }
     $('status').textContent='Offline · '+outbox.length+' buffered'
     await new Promise(r=>setTimeout(r,900))
   }
 }
 sending=false
}
window.onbeforeunload=e=>{if(running||outbox.length){e.preventDefault();e.returnValue=''}}
const defaults=[{id:'tray',name:'Inspection tray',mode:0,line:100,direction:0},{id:'belt',name:'Assembly Line A',mode:1,line:50,direction:0}]
function selectObject(){
 showDetector()
 const custom=profiles.find(p=>'custom/'+p.id===val('object'))
 $('manage').hidden=!custom
 $('engine').textContent=isWorld()?'YOLO-World':custom?'OpenCV · reference':'YOLOv4-tiny'
 $('conf').value=custom?.conf||35
 labels()
}
$('object').onchange=selectObject
function preference(key){
 try{return localStorage[key]}catch{return undefined}
}
function legacyRows(key,size){
 try{
   const rows=JSON.parse(preference(key)||'[]')
   return Array.isArray(rows)?rows.filter(r=>Array.isArray(r)&&r.length>=size):[]
 }catch{return []}
}
async function reloadData(object=val('object'),stationId=val('station')){
 const data=await api('config')
 records=data.sessions
 await readRuns()
 const old=legacyRows('sessions',9)
 for(const row of old)if(!records.some(r=>r[0]===row[0])){
   const copy=row.slice()
   while(copy.length<14)copy.push('')
   if(!copy[14])copy[14]='legacy-'+Date.parse(row[0])
   records.push(copy)
 }
 historyTable()
 if(running)return
 catalog=data.names;profiles=data.profiles
 stations=[...defaults.map(st=>data.stations.find(s=>s.id===st.id)||st),...data.stations.filter(s=>!defaults.some(d=>d.id===s.id))]
 const prior=legacyRows('stations',2)
 for(const [name,mode,direction,line] of prior)if(!stations.some(s=>s.name===name))stations.push({id:uuid(),name,mode,direction,line})
 $('station').replaceChildren(...stations.map(s=>new Option(s.name,s.id)))
 if(stations.some(s=>s.id===stationId))$('station').value=stationId
 $('object').replaceChildren(...catalog.map((name,i)=>new Option(name,'detect/'+i)),...profiles.map(p=>new Option(p.name,'custom/'+p.id)))
 worldMissing=data.smartMissing
 if(object.startsWith('world/'))setWorld(object.slice(6))
 if([...$('object').options].some(o=>o.value===object))$('object').value=object
 selectObject();station();populateOptions();applyPreferences(data)
 $('demo').disabled=false
 $('addCamera').hidden=!data.mobile||(!data.cloudHost&&location.protocol!=='http:')
 if(data.cloudHost){
   cloudDashboard=true
   $('archives').hidden=false
   $('cameraPair').querySelector('p').textContent='Scan this private QR on your camera phone. Allow camera access and enter the four digits here within five minutes. Video is processed on the cloud server.'
   $('pair').querySelector('p').textContent='This private link grants access to the full phone app and saved sessions. Share it only with a trusted operator.'
   $('cameraHint').textContent='Pair one camera phone. Camera images are sent to the cloud server for counting.'
   if(!$('cloudLogout')){
     const form=document.createElement('form')
     form.id='cloudLogout';form.method='post';form.action='/logout'
     const button=document.createElement('button')
     button.textContent='Sign out';form.append(button)
     $('connect').parentElement.append(form)
   }
 }
 if(!data.mobile){
   $('source').options.length=2;$('remoteSnap').hidden=$('phoneFrame').hidden=true
   $('cameraHint').textContent='Phone service unavailable. Connect the PC to private Wi-Fi and restart Phone.cmd. Check its console for details.'
 }
 else if(location.protocol==='https:'&&!data.cloudHost){
   $('cameraHint').textContent='Choose this device to count here. For camera-only mode, scan the Add camera QR on the host.'
 }
 else if(data.cloudHost||location.protocol==='http:'){
   $('connect').hidden=false
   if(data.cameraVersion!==2){
     startupNotice('An older phone service is running. Save any active session, close the Phone.cmd console and restart Phone.cmd. Use the newly opened tab to pair.')
   }
   if(!cameraHost){
     cameraHost=true
     $('addCamera').hidden=false
     await cameraStatus(true)
   }
   action('connect',async()=>{
     $('address').textContent=data.mobile
     if($('qr').src)URL.revokeObjectURL($('qr').src)
     $('qr').src=URL.createObjectURL(await api('qr'))
     $('pair').showModal()
   })
 }
 $('start').disabled=false;$('status').textContent='Ready';renderPage()
}
action('refresh',()=>reloadData())
function correct(n,reason){
 if(!Number.isSafeInteger(n)||!n||total+offset+n<0)throw Error('Use a nonzero whole number that keeps the total at or above zero.')
 offset+=n;corrections.push([n,reason,new Date().toISOString()].join(' · '));show();afterCorrection()
}
action('plus',()=>correct(1,'Manual addition'))
action('minus',()=>correct(-1,'Manual subtraction'))
$('adjust').onclick=()=>{
 if(!paused)pause()
 $('delta').value='';$('reason').value='';$('correction').showModal()
}
action('apply',()=>{
 if(!val('reason').trim())throw Error('Add a reason for this correction.')
 correct(+val('delta'),val('reason').trim());$('correction').close()
})
function agreement(raw,truth){
 if(truth===''||truth==null)return 'Not verified'
 if(!truth)return raw?raw+' false counts':'Empty verified'
 const difference=Math.abs(raw-truth)
 if(!difference)return '100.00%'
 const units=Math.max(0,Math.floor(((truth-difference)*20000+truth)/(2*truth)))
 return units===10000?'>99.99%':(units/100).toFixed(2)+'%'
}
function audit(row){
 if(row.length<17)return ['','','','Not verified']
 const [raw,truth]=row.slice(15)
 return [raw,truth,truth===''?'':Math.abs(raw-truth),agreement(raw,truth)]
}
function verification(){return val('verified')===''?'':Number(val('verified'))}
function updateAccuracy(){
 const truth=verification()
 if(truth!==''&&(!Number.isSafeInteger(truth)||truth<0||truth>999999999)){
   $('accuracyValue').textContent='Enter a whole count from 0 to 999999999'
   return
 }
 $('accuracyValue').textContent='Auto '+total+' · Accuracy '+agreement(total,truth)
}
$('verified').oninput=updateAccuracy
let finishedAt
$('finish').onclick=async()=>{
 if(busy)return
 if(!paused)pause()
 if(source===3){
   if(outbox.length){$('note').textContent='Waiting for buffered frames. Stop again after transfer or resume sharing.';return}
   stop();return
 }
 if(!frameCount){if(source===2)await api('leave','1').catch(()=>{});stop();$('note').textContent='No frames received. Session cancelled.';return}
 if(source===2){
   try{
     const state=await api('frame/'+seq)
     depth=state.depth
   }catch{$('note').textContent='Reconnect to the server before saving.';return}
 }
 $('reviewText').textContent=$('count').textContent+' × '+textOf('object')+' · '+textOf('station')+' · '+corrections.length+' corrections.'+(source===2&&depth?' '+depth+' frames still pending. Go back and resume to process them, or save only the reviewed count.':'')
 if($('verified').validity?.valid===false)$('accuracyPanel').open=true
 if(!$('verified').reportValidity())return
 $('reviewAccuracy').textContent='Automatic count '+total+' · Count accuracy: '+agreement(total,verification())
 finishedAt=new Date().toISOString();$('review').showModal()
}
action('confirm',async()=>{
 const row=[started,finishedAt,textOf('object'),textOf('station'),$('mode').selectedIndex?'Continuous':entries?'Area arrivals':'Instant',val('source'),val('batch'),val('target'),Math.max(0,total+offset),offset,region.map(v=>+(v*100).toFixed(2)).join(' / '),$('mode').selectedIndex?val('direction'):'',val('conf'),corrections.join(' | '),sessionId,total,verification()]
 await saveRun(true)
 await post('sessions',row)
 if(source===2)await api('leave','1').catch(()=>{})
 runs=runs.filter(r=>r.id!==sessionId).concat([{...run,total,offset}]);records.unshift(row);historyTable();$('review').close();stop();report(row)
})
const headers=['Started','Finished','Object','Station','Method','Source','Batch','Target','Actual','Correction','Region % (x1 / y1 / x2 / y2)','Direction','Confidence %','Correction log','Session ID','Automatic count','Verified count','Absolute error','Count accuracy']
function report(row){
 row=[...row.slice(0,15),...audit(row)]
 $('details').replaceChildren()
 showEvidence(row[14])
 for(const i of [8,18,15,16,17,2,3,4,5,6,7,0,1,9,13,10,11,12,14]){
   const line=document.createElement('div'),b=document.createElement('b'),v=document.createElement('span')
   b.textContent=headers[i]
   v.textContent=i<2?new Date(row[i]).toLocaleString():String(row[i]??'')||'—'
   if(i===7&&row[i])v.textContent+=row[8]>=+row[i]?' · Reached':' · Below target'
   line.append(b,v);$('details').append(line)
 }
 $('single').onclick=()=>exportCSV([row]);$('report').showModal()
}
function matchingRows(){
 const key=val('searchHistory').toLowerCase().trim()
 const shift=val('shiftSearch').trim().toLowerCase()
 const shifts=new Map(runs.map(r=>[r.id,r.options?.shift||'Unassigned']))
 const target=val('targetFilter'),check=val('auditFilter')
 return records.filter(r=>{
   if(shift&&!(shifts.get(r[14])||'Unassigned').toLowerCase().includes(shift))return false
   const status=+r[7]>0?(r[8]>=+r[7]?'Reached':'Below target'):'No target'
   if(target!=='All sessions'&&target!==status)return false
   const result=r.length<17||r[16]===''?'Not verified':r[15]===r[16]?'Matches verified':'Differs from verified'
   if(check!=='All sessions'&&check!==result)return false
   return !key||[...r.slice(0,9),new Date(r[0]).toLocaleString(),r[14]].join(' ').toLowerCase().includes(key)
 })
}
let historyPageNumber=0
function historyTable(reset=true){
 if(reset)historyPageNumber=0
 const filtered=matchingRows()
 analytics(filtered)
 const root=$('records');root.replaceChildren();$('csv').disabled=!filtered.length
 const start=historyPageNumber*25
 $('historySummary').textContent=filtered.length?((start+1)+'–'+Math.min(start+25,filtered.length)+' of '+filtered.length+' sessions'):'No matching sessions'
 $('previousRows').disabled=historyPageNumber===0
 $('nextRows').disabled=start+25>=filtered.length
 if(!records.length){root.textContent='Saved sessions from this PC and paired devices appear here.';return}
 const table=document.createElement('table');root.append(table)
 for(const row of [headers,...filtered.slice(start,start+25)]){
   const tr=table.insertRow(),cell=tr.insertCell()
   if(row!==headers){
     const button=document.createElement('button');button.textContent='Report';button.onclick=()=>report(row);cell.append(button)
   }
   for(const i of [0,2,3,4,6,7,8,18]){
     const td=document.createElement(row===headers?'th':'td')
     td.textContent=i===18&&row!==headers?audit(row)[3]:i===0&&row!==headers?new Date(row[i]).toLocaleString():row[i]
     tr.append(td)
   }
 }
}
function exportCSV(rows){
 const csv=[headers,...rows.map(r=>[...r.slice(0,15),...audit(r)])].map(row=>row.map(v=>'"'+String(v).replace(/^([\s]*[=+@-])/,"'$1").replaceAll('"','""')+'"').join(',')).join('\r\n')
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'}));a.download='counts.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
$('csv').onclick=()=>exportCSV(matchingRows())
$('shiftSearch').oninput=$('searchHistory').oninput=$('targetFilter').onchange=$('auditFilter').onchange=()=>historyTable()
$('clearHistoryFilters').onclick=()=>{
 $('shiftSearch').value=$('searchHistory').value=''
 $('targetFilter').selectedIndex=$('auditFilter').selectedIndex=0
 historyTable()
}
$('previousRows').onclick=()=>{historyPageNumber--;historyTable(false)}
$('nextRows').onclick=()=>{historyPageNumber++;historyTable(false)}
let refs=[],profileId,selection,origin,shot,objStep=1
function objectStep(n){
 objStep=n
 $('objStep').textContent='OBJECT · '+n+' / 4'
 $('objTitle').textContent=['Select an object','Confirm outline','Test recognition','Save object'][n-1]
 $('objName').hidden=$('saveRef').hidden=n!==4
 $('objSource').hidden=$('confirmCrop').hidden=n!==1
 $('reviewSaved').hidden=n!==1||!refs.length||!shot
 $('addRef').hidden=n!==2
 $('objTesting').hidden=$('testRef').hidden=n!==3
 $('refs').hidden=n===2||n===4
 $('calibrate').scrollTop=0
 if(n===1){preview();$('feedback').textContent='Drag around a single object, then confirm.'}
 if(n===2)$('feedback').textContent='Check that the yellow outline contains only one complete object.'
}
$('objBack').onclick=()=>{
 if(objStep===1)return $('calibrate').close()
 if(objStep===4)return objectStep(3)
 updateRefs();objectStep(1)
}
$('confirmCrop').onclick=()=>objectStep(2)
$('moreRefs').onclick=()=>objectStep(1)
$('reviewSaved').onclick=()=>objectStep(3)
$('matchesOK').onclick=()=>objectStep(4)
action('objSample',async()=>useShot(await imageOf((await api('sample')).photo)))
const crop=$('crop'),brush=crop.getContext('2d')
function preview(boxes=[]){
 if(!shot)return
 brush.drawImage(shot,0,0);brush.lineWidth=3;brush.strokeStyle='#35ffa4'
 for(const box of boxes)brush.strokeRect(...box.slice(0,4))
 if(selection){brush.strokeStyle='#ffd442';brush.strokeRect(...selection)}
}
function updateRefs(){
 $('refs').replaceChildren()
 refs.forEach((src,i)=>{
   const b=document.createElement('button'),img=new Image()
   img.src=src;b.append(img,' ×');b.title='Remove reference '+(i+1)
   b.onclick=()=>{refs.splice(i,1);updateRefs()};$('refs').append(b)
 })
 $('matchesOK').disabled=$('saveRef').disabled=true;$('testRef').disabled=!refs.length||!shot
 $('reviewSaved').hidden=objStep!==1||!refs.length||!shot
 $('feedback').textContent=refs.length+' / 6 references · Test before saving.'
}
function calibrate(profile){
 refs=profile?[...profile.refs]:[];profileId=profile?.id||uuid()
 $('profileName').value=profile?.name||'';$('sample').value=''
 $('matchConf').value=profile?.conf||78;$('matchLabel').value=val('matchConf')+'%'
 selection=shot=origin=null;crop.hidden=true;$('confirmCrop').disabled=$('addRef').disabled=true;updateRefs();objectStep(1);$('calibrate').showModal()
}
$('learn').onclick=()=>calibrate()
$('manage').onclick=()=>calibrate(profiles.find(p=>'custom/'+p.id===val('object')))
function useShot(img){
 const w=img.videoWidth||img.naturalWidth,h=img.videoHeight||img.naturalHeight,k=Math.min(1,900/Math.max(w,h))
 shot=document.createElement('canvas');crop.width=shot.width=w*k;crop.height=shot.height=h*k
 shot.getContext('2d').drawImage(img,0,0,crop.width,crop.height)
 selection=null;crop.hidden=false;$('confirmCrop').disabled=$('addRef').disabled=true;preview();updateRefs()
}
$('sample').onchange=async()=>{
 const file=$('sample').files[0];if(!file)return
 const src=URL.createObjectURL(file)
 try{useShot(await imageOf(src))}catch{$('feedback').textContent='Choose a readable photo.'}finally{URL.revokeObjectURL(src)}
}
action('snap',async()=>{
 const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment',width:{ideal:960}}})
 try{video.srcObject=media;await video.play();await new Promise(r=>setTimeout(r,600));useShot(video)}
 finally{media.getTracks().forEach(t=>t.stop());video.srcObject=null}
})
action('remoteSnap',async()=>{
 const data=await api('latest')
 if(!data.image)throw Error('Start sharing from the camera phone first.')
 useShot(await imageOf('data:image/jpeg;base64,'+data.image))
})
function point(e){
 const r=crop.getBoundingClientRect()
 return [Math.round(Math.max(0,Math.min(1,(e.clientX-r.left)/r.width))*crop.width),Math.round(Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))*crop.height)]
}
crop.onpointerdown=e=>{if(objStep!==1)return;crop.setPointerCapture(e.pointerId);origin=point(e)}
crop.onpointermove=e=>{
 if(!origin)return
 const [x,y]=point(e),[a,b]=origin
 selection=[Math.min(x,a),Math.min(y,b),Math.abs(x-a),Math.abs(y-b)]
 $('confirmCrop').disabled=$('addRef').disabled=selection[2]<12||selection[3]<12||Math.max(selection[2],selection[3])>450
 $('feedback').textContent=$('confirmCrop').disabled?'Select a region between 12 and 450 pixels on each side.':'Check the outline and confirm your selection.'
 preview()
}
crop.onpointerup=e=>{crop.onpointermove(e);origin=null}
crop.onpointercancel=()=>{origin=null}
$('addRef').onclick=()=>{
 if(refs.length>=6)return alert('Six references are already selected.')
 const tile=document.createElement('canvas');tile.width=selection[2];tile.height=selection[3]
 tile.getContext('2d').drawImage(shot,...selection,0,0,tile.width,tile.height)
 refs.push(tile.toDataURL('image/jpeg',.94));selection=null;$('confirmCrop').disabled=$('addRef').disabled=true;preview();updateRefs();objectStep(3)
}
$('matchConf').oninput=()=>{$('matchLabel').value=val('matchConf')+'%';updateRefs()}
action('testRef',async()=>{
 const boxes=await post('preview',{refs,image:shot.toDataURL('image/jpeg',.84),conf:+val('matchConf')/100})
 selection=null;$('confirmCrop').disabled=$('addRef').disabled=true;preview(boxes)
 $('feedback').textContent=boxes.length+' matches · Check the green outlines before saving.'
 $('matchesOK').disabled=$('saveRef').disabled=!boxes.length
})
action('saveRef',async()=>{
 const name=val('profileName').trim()
 if(!name||catalog.some(n=>n.toLowerCase()===name.toLowerCase()))throw Error('Enter a distinct name for the object.')
 await post('profiles',{...profiles.find(p=>p.id===profileId),id:profileId,name,refs,conf:+val('matchConf')})
 await reloadData('custom/'+profileId);$('calibrate').close();goPage('setup')
})


action('unpair',async()=>{
 if(running)throw Error('Finish your session first.')
 await api('unpair','1')
 resetCamera()
 $('pair').close()
 await reloadData()
 $('note').textContent='Previous phone links revoked. Pair again to reconnect.'
})
action('demo',async()=>{
 const sample=await api('sample')
 const id='demo-rings'
 if(!profiles.some(p=>p.id===id)){
   await post('profiles',{id,name:'Sample · washers',conf:78,refs:sample.refs})
 }
 await reloadData('custom/'+id,'tray')
 const data=new DataTransfer()
 data.items.add(new File([await (await fetch(sample.photo)).blob()],'washers.jpg',{type:'image/jpeg'}))
 cameraChoice(1);$('file').files=data.files
 $('mode').selectedIndex=0;labels();$('line').value=100;$('conf').value=78;labels()
 region=[0,0,1,1];entries=false;goPage('setup');$('batch').value='Sample';$('target').value='3'
 await $('start').onclick()
})

let cameraHost=false,cameraPaired=false,cameraTimer,cameraVersion=0
function cameraChoice(index){
 $('source').selectedIndex=index
 labels()
 $('sourceSummary').textContent=val('source')
 $('fileCamera').setAttribute('aria-pressed',String(index===1))
 $('localCamera').setAttribute('aria-pressed',String(index===0))
 $('addCamera').setAttribute('aria-pressed',String(index===2))
 if(!cameraPaired)$('cameraState').textContent=val('source')
}
function resetCamera(){
 if(expandedStage===$('previewStage'))closeStage()
 $('expandPhone').hidden=true
 cameraVersion++;clearTimeout(cameraTimer);cameraPaired=false
 $('checkPhone').hidden=true;$('phoneTest').textContent=''
 $('endCamera').hidden=true
 $('phonePreview').hidden=true
 $('phonePreview').removeAttribute('src')
 $('remoteTitle').textContent='Add camera'
 $('cameraHint').textContent='Connect another phone to capture video and count here.'
 cameraChoice(0)
}
async function cameraStatus(restore=false){
 const version=cameraVersion
 clearTimeout(cameraTimer)
 try{
   const status=await api('camera-status')
   if(version!==cameraVersion)return
   if(!status.paired){
     if(cameraPaired&&!running)resetCamera()
     return
   }
   cameraPaired=true
   if(restore&&!running)cameraChoice(2)
   $('cameraState').textContent=status.live?'Connected · Camera phone':'Waiting for camera phone'
   $('cameraHint').textContent=status.live?'Video from the phone is available. Choose your object and station to count here.':'Keep the camera page open and tap Enable camera on the phone.'
   $('remoteTitle').textContent='Paired camera'
   $('checkPhone').hidden=false
   $('endCamera').hidden=false
   if(!status.live){
     if(expandedStage===$('previewStage'))closeStage()
     $('expandPhone').hidden=$('phonePreview').hidden=true
   }
   if(status.live&&!running&&page==='home'){
     const shot=await api('latest')
     if(version!==cameraVersion)return
     if(shot.image){
       $('phonePreview').src='data:image/jpeg;base64,'+shot.image
       $('expandPhone').hidden=$('phonePreview').hidden=false
     }
   }
 }catch{if(version===cameraVersion)$('cameraState').textContent='Host unavailable'}
 if(version===cameraVersion&&cameraPaired)cameraTimer=setTimeout(()=>cameraStatus(),expandedStage===$('previewStage')?240:2000)
}
async function inviteCamera(){
 if(running||cameraPaired)return
 $('cameraCode').value='';$('pairError').textContent=''
 const data=await api('camera-invite','1')
 $('cameraLink').textContent=data.link
 const qr=await api('camera-qr')
 if($('cameraQR').src)URL.revokeObjectURL($('cameraQR').src)
 $('cameraQR').src=URL.createObjectURL(qr)
 if(!$('cameraPair').open)$('cameraPair').showModal()
}
action('addCamera',()=>cameraPaired?cameraChoice(2):inviteCamera())
action('setupCamera',inviteCamera)
action('renewCamera',inviteCamera)
action('approveCamera',async()=>{
 try{
   const code=val('cameraCode').trim()
   if(!/^\d{4}$/.test(code))throw Error('Enter the four digits shown on the phone.')
   await api('camera-pair',code)
   cameraPaired=true;cameraVersion++;cameraChoice(2)
   $('cameraPair').close()
   await cameraStatus()
 }catch(e){$('pairError').textContent=e.message}
})
action('endCamera',async()=>{
 if(running)return
 await api('camera-end','1')
 resetCamera()
})
action('fileCamera',()=>{
 if(running)return
 cameraChoice(1)
 goPage('setup')
 $('file').click()
})
action('localCamera',async()=>{
 if(running)return
 if(cameraPaired)await api('camera-end','1')
 resetCamera()
 $('cameraHint').textContent='Capture and count on this device.'
})
$('source').onchange=()=>cameraChoice($('source').selectedIndex)
action('train',async()=>{
 const profile=profiles.find(p=>'custom/'+p.id===detailId)
 if(!profile||running)return
 const files=Array.from($('negative').files)
 if(files.length>6)throw Error('Choose at most six examples.')
 const negative=files.length||$('clearNegative').checked?[]:profile.negative||[]
 for(const file of files){
   const url=URL.createObjectURL(file)
   try{
     const image=await imageOf(url),tile=document.createElement('canvas')
     const ratio=Math.min(1,320/Math.max(image.naturalWidth,image.naturalHeight))
     tile.width=image.naturalWidth*ratio;tile.height=image.naturalHeight*ratio
     tile.getContext('2d').drawImage(image,0,0,tile.width,tile.height)
     negative.push(tile.toDataURL('image/jpeg',.92))
   }finally{URL.revokeObjectURL(url)}
 }
 await post('profiles',{...profile,negative,dense:$('dense').checked,angles:+val('angles')})
 await reloadData(detailId)
 $('trained').textContent+=' · Saved. Test against a separate image before production.'
})

action('checkPhone',async()=>{
 const version=cameraVersion
 const test=$('phoneTest')
 test.textContent='Checking incoming frames for five seconds…'
 const first=await api('camera-status'),start=Date.now()
 await new Promise(resolve=>setTimeout(resolve,5000))
 const last=await api('camera-status')
 if(version!==cameraVersion||!last.paired)return
 const frames=last.sequence-first.sequence
 test.textContent=last.live&&frames>0
   ?frames+' new frames received at '+(1000*frames/(Date.now()-start)).toFixed(1)+' frames/s. Start a session to test detection.'
   :'No continuous feed. Enable the camera on the other phone and check Wi-Fi.'
})

// YOLO-World uses one virtual object entry so sessions keep their prompt list.
let worldMissing,priorObject='detect/0'
function isWorld(){return val('object').startsWith('world/')}
function worldLabels(){
 return [...new Set(val('worldText').split(',').map(s=>s.trim().replace(/\s+/g,' ').toLowerCase()).filter(Boolean))]
}
function setWorld(text){
 if(!isWorld()&&val('object'))priorObject=val('object')
 $('worldText').value=text
 const words=worldLabels().join(', ')
 const normal=Array.from($('object').options).filter(o=>!o.value.startsWith('world/'))
 const entry=new Option('Smart: '+(words||'Enter a description'),'world/'+words)
 $('object').replaceChildren(...normal,entry)
 $('object').value=entry.value
 showDetector()
}
function showDetector(){
 const smart=isWorld()
 $('standardMode').setAttribute('aria-pressed',String(!smart))
 $('worldMode').setAttribute('aria-pressed',String(smart))
 $('worldControls').hidden=!smart
 $('standardControls').hidden=smart
 if(smart){
   $('worldText').value=val('object').slice(6)
   $('worldHelp').textContent=worldMissing===undefined?'Restart Phone.cmd for Smart Mode.':worldMissing.length?'Run SmartSetup.cmd on the PC, then restart. Missing: '+worldMissing.join(', '):'YOLO-World · Use 1–8 short English descriptions, separated by commas.'
   $('engine').textContent='YOLO-World'
 }
}
function checkWorld(){
 const words=worldLabels()
 const error=!words.length||words.length>8||words.some(t=>t.length>64)||words.join(', ').length>360
 if(error||worldMissing===undefined||worldMissing.length){
   $('note').textContent=error?'Enter 1 to 8 descriptions, up to 64 characters each.':$('worldHelp').textContent
   $('worldText').focus()
   return false
 }
 return true
}
$('worldMode').onclick=()=>{
 if(!isWorld()){setWorld(val('worldText'));$('conf').value=25;labels()}
 $('worldText').focus()
}
$('standardMode').onclick=()=>{
 if(!isWorld())return
 const options=Array.from($('object').options).filter(o=>!o.value.startsWith('world/'))
 $('object').replaceChildren(...options)
 if(options.some(o=>o.value===priorObject))$('object').value=priorObject
 selectObject()
 $('note').textContent=''
}
$('worldText').oninput=()=>{
 const raw=val('worldText')
 const caret=$('worldText').selectionStart
 setWorld(raw)
 $('worldText').value=raw
 if(caret!=null)$('worldText').setSelectionRange(caret,caret)
}
