import React,{useState,useEffect,useRef} from 'react';
import {useRoomContext,useLocalParticipant,useConnectionState} from '@livekit/components-react';
import {Track,RoomEvent,ConnectionState} from 'livekit-client';
import {api} from './api';
import RecordingLibrary from './FileSharing';
import {recordingFileName} from './recordingParts';
import ScreenStage from './ScreenStage';
import CameraPanel from './CameraPanel';
import {canPublishSource,publishScreen,toggleMicrophone} from './mediaPolicy';
import RoomLifecycle from './RoomLifecycle';
import MediaDiagnostics from './MediaDiagnostics.jsx';
import {LocalRecorder,segmentMetadata,getSegment,removeSegment,recordingSupport,mediaError} from './recording';
import {recordingDeliveryProblem,MAX_FILE_BYTES} from './uploadPolicy';
import {MemberPanel,RoomSettings} from './RoomManagement';
import Icon from './ui/Icon';
import {ConfirmationModal} from './ui/Feedback';
import {RoomPresenceProvider,PresenceHeader,PresenceSpeaker,PresenceParticipants} from './room/RoomPresence';
import BottomNavigation from './room/BottomNavigation';
import ScreenShareButton from './room/ScreenShareButton';
import useRoomActivity from './room/useRoomActivity';
import InteractionDrawer from './room/InteractionDrawer';
import HandNotificationStack from './room/HandNotificationStack';
import {createHandTracker,notificationPermission,requestNotificationPermission,sendBrowserHandNotification} from './room/handNotifications';

export default function Classroom({initial,user,busy,run,leave,error,setError,notice,onConnect,navigationRequest,onSectionChange,roomSyncVersion=0,onRegisterBack}){
 const room=useRoomContext(),connectionState=useConnectionState();
 const {localParticipant,isMicrophoneEnabled,isScreenShareEnabled}=useLocalParticipant();
 const [detail,setDetail]=useState(initial),[recording,setRecording]=useState(false),[version,setVersion]=useState(0),[deliveryTarget,setDeliveryTarget]=useState('self');
 const [mediaCleanupPending,setMediaCleanupPending]=useState(false);
 const [tab,setActiveTab]=useState(()=>navigationRequest?.section||'live'),[confirm,setConfirm]=useState(null);
 const [visited,setVisited]=useState(()=>({live:true,[navigationRequest?.section||'live']:true}));
 function setTab(value){setVisited(previous=>previous[value]?previous:{...previous,[value]:true});setActiveTab(value);onSectionChange?.(value);}
 useEffect(()=>{if(navigationRequest)setTab(navigationRequest.section);},[navigationRequest]);
 const recorder=useRef(null);
 const [recordSeconds,setRecordSeconds]=useState(0);
 const recordingProblem=recordingSupport();
 useEffect(()=>{
  if(!recording)return;
  const started=Date.now();setRecordSeconds(0);
  const timer=setInterval(()=>setRecordSeconds(Math.floor((Date.now()-started)/1000)),1000);
  const warn=event=>{event.preventDefault();event.returnValue='';};
  window.addEventListener('beforeunload',warn);
  return ()=>{clearInterval(timer);window.removeEventListener('beforeunload',warn);};
 },[recording]);
 const id=initial.id,managed=['teacher','admin'].includes(detail.role),connected=connectionState===ConnectionState.Connected;
 const [interactionPanel,setInteractionPanel]=useState(null);
 const [handAlerts,setHandAlerts]=useState([]);
 const [notifPermission,setNotifPermission]=useState(()=>notificationPermission());
 const handTracker=useRef(createHandTracker()),handTimers=useRef(new Map());
 const interaction=useRoomActivity(room,id,()=>reload().catch(error=>setError(error.message)));
 function dismissHandAlert(key){
  clearTimeout(handTimers.current.get(key));
  handTimers.current.delete(key);
  setHandAlerts(previous=>previous.filter(item=>item.key!==key));
 }
 useEffect(()=>{
  handTracker.current.reset();
  handTimers.current.forEach(timer=>clearTimeout(timer));
  handTimers.current.clear();
  setHandAlerts([]);
  return ()=>{handTimers.current.forEach(timer=>clearTimeout(timer));handTimers.current.clear();};
 },[id]);
 useEffect(()=>{
  const state=interaction.state;
  if(!state)return;
  const queuedIds=new Set((state.queue||[]).map(person=>person.user_id));
  setHandAlerts(previous=>previous.filter(item=>!state.ended&&state.can_manage&&queuedIds.has(item.user_id)));
  const added=handTracker.current.update(state,user.id);
  if(!added.length)return;
  const now=Date.now();
  const created=added.map((person,index)=>({key:`${person.user_id}-${now}-${index}`,user_id:person.user_id,name:person.name}));
  setHandAlerts(previous=>[...previous,...created].slice(-4));
  for(const item of created){
   const timer=setTimeout(()=>dismissHandAlert(item.key),8000);
   handTimers.current.set(item.key,timer);
   sendBrowserHandNotification(item,{roomId:id,roomTitle:detail.title,onOpen:()=>setInteractionPanel('queue')});
  }
 },[interaction.state,id,user.id,detail.title]);
 async function enableNotifications(){
  const permission=await requestNotificationPermission();
  setNotifPermission(permission);
  if(permission==='granted')notice('Brauzer bildirishnomalari yoqildi.');
  else if(permission==='denied')setError('Brauzer sozlamalarida bildirishnomalar taqiqlangan.');
 }
 useEffect(()=>{if(!managed&&tab==='management')setActiveTab('live');},[managed,tab]);
 const connecting=[ConnectionState.Connecting,ConnectionState.Reconnecting,ConnectionState.SignalReconnecting].includes(connectionState);
 const mediaAvailable=detail.media?.available===true&&!detail.ended;
 const canMic=detail.can_mic&&canPublishSource(localParticipant,Track.Source.Microphone);
 const canScreen=detail.can_screen&&canPublishSource(localParticipant,Track.Source.ScreenShare);
 async function reload(){
  const current=await api('/rooms/'+id);setDetail(current);return current;
 }
 useEffect(()=>{if(roomSyncVersion>0)reload().catch(()=>{});},[roomSyncVersion,id]);
 useEffect(()=>{
  if(deliveryTarget==='self'||deliveryTarget==='all')return;
  if(deliveryTarget==='group'){if(!detail.group_linked)setDeliveryTarget('self');return;}
  if(!detail.members.some(member=>String(member.id)===String(deliveryTarget)&&member.telegram_id>0))setDeliveryTarget('self');
 },[deliveryTarget,detail.group_linked,detail.members]);
 useEffect(()=>{
  let timer,disposed=false;
  const refreshAfterEvent=()=>{clearTimeout(timer);timer=setTimeout(()=>{if(!disposed)reload().catch(problem=>setError(problem.message));},200);};
  const disconnected=()=>{recorder.current?.stop().catch(problem=>setError(problem.message));setRecording(false);refreshAfterEvent();};
  const events=[RoomEvent.ParticipantConnected,RoomEvent.ParticipantDisconnected,RoomEvent.ParticipantMetadataChanged,RoomEvent.ParticipantPermissionsChanged];
  let lastVisibleRefresh=0;
  const refreshOnReturn=()=>{if(document.visibilityState==='visible'&&Date.now()-lastVisibleRefresh>1000){lastVisibleRefresh=Date.now();refreshAfterEvent();}};
  document.addEventListener('visibilitychange',refreshOnReturn);window.addEventListener('focus',refreshOnReturn);
  events.forEach(event=>room.on(event,refreshAfterEvent));room.on(RoomEvent.Disconnected,disconnected);
  return ()=>{disposed=true;clearTimeout(timer);document.removeEventListener('visibilitychange',refreshOnReturn);window.removeEventListener('focus',refreshOnReturn);events.forEach(event=>room.off(event,refreshAfterEvent));room.off(RoomEvent.Disconnected,disconnected);recorder.current?.stop().catch(()=>{});};
 },[room,id]);
 async function stopRecording(){
  await recorder.current?.stop();recorder.current=null;setRecording(false);setVersion(value=>value+1);
 }
 async function sendRecordings(){
  let failed=0,large=0,unfinished=0,sent=0;
  for(const metadata of await segmentMetadata(id)){
   if(recordingDeliveryProblem(metadata)){if(metadata.size>MAX_FILE_BYTES)large++;else unfinished++;continue;}
   try{
    const item=await getSegment(metadata.id);
    if(!item){failed++;continue;}
    if(item.blob.size>MAX_FILE_BYTES){large++;continue;}
    const data=new FormData();data.append('file',item.blob,recordingFileName(item));data.append('target',deliveryTarget);data.append('upload_id',item.id);
    const result=await api('/rooms/'+id+'/upload','POST',data);
    if(result.delivery?.complete&&result.delivery?.file_available){await removeSegment(item.id);sent++;}
    else failed++;
   }catch{failed++;}
  }
  setVersion(value=>value+1);
  if(failed)throw new Error('Ayrim yozuvlar yetkazilmadi. Lokal nusxalar saqlangan; yuborish holatini tekshiring.');
  return [
   sent?sent+' ta yozuv Telegram’ga yuborildi.':'',
   large?'Katta yozuv qismlari lokal saqlandi. Bot chegarasi 45 MiB: yuklab olib Telegram ilovasi orqali yuboring.':'',
   unfinished?'Yakunlanmagan yozuvlar lokal saqlandi. Avval yuklab olib tekshiring.':''
  ].filter(Boolean).join(' ')||'Yuboriladigan yangi yozuv yo‘q.';
 }
 async function startRecording(){
  if(recordingProblem)throw new Error(recordingProblem);
  await stopRecording();
  const screen=localParticipant.getTrackPublication(Track.Source.ScreenShare)?.track?.mediaStreamTrack;
  if(!screen)throw new Error('Avval ekran ulashing.');
  const capture=new LocalRecorder(room,id,({final=true}={})=>{setVersion(value=>value+1);if(final)setRecording(false);},problem=>{setError(problem.message);setRecording(false);});
  recorder.current=capture;
  try{await capture.start(screen);setRecording(true);}catch(problem){recorder.current=null;throw problem;}
 }
 async function share(){
  if(isScreenShareEnabled){await stopRecording();await localParticipant.setScreenShareEnabled(false);return;}
  try{await publishScreen(localParticipant);}catch(problem){throw new Error(mediaError(problem));}
  if(managed){
   try{await startRecording();}
   catch(problem){setError('Ekran ulashilmoqda, lekin yozuv boshlanmadi: '+mediaError(problem));}
  }
 }
 async function selectInTelegram(kind){
  const selection=await api('/rooms/'+id+'/selection','POST',{kind});
  await reload();
  const telegram=window.Telegram?.WebApp;
  if(telegram?.initData&&telegram.openTelegramLink){
   telegram.openTelegramLink(selection.deep_link);
   telegram.close();
  }else{
   const opened=window.open(selection.deep_link,'_blank','noopener,noreferrer');
   if(!opened)location.assign(selection.deep_link);
  }
 }
 async function action(member,operation){
  await api('/rooms/'+id+'/members/'+member.id,'POST',{action:operation});await reload();notice(operation==='restore'?'A’zoga qayta kirish ruxsati berildi.':operation==='kick'?'A’zo chiqarildi. Chiqarilganlar ro‘yxatidan qaytarish mumkin.':'A’zo huquqlari yangilandi.');
 }
 async function endLesson(){
  await stopRecording();
   const result=await api('/rooms/'+id+'/end','POST');
   setMediaCleanupPending(result.media_closed===false);
   await room.disconnect();await reload();
   notice('Dars tugatildi. Saqlangan yozuvlar va materiallarni ulashishingiz mumkin.');
   try{notice('Dars tugatildi. '+await sendRecordings());}catch(problem){setError('Dars tugatildi. Yozuv yuborilmadi: '+problem.message+' Lokal nusxalar saqlangan.');}
 }
 async function retryMediaCleanup(){
  const result=await api('/rooms/'+id+'/end','POST');
  setMediaCleanupPending(result.media_closed===false);
  if(result.media_closed)notice('Jonli ulanishlar uzildi. Dars yopiq qoladi.');
 }
 async function reopenLesson(){
  await api('/rooms/'+id+'/reopen','POST');
  setMediaCleanupPending(false);
  await reload();
  notice('Dars qayta faollashdi. Avvalgi a’zolar yangi taklifsiz kirishi mumkin.');
 }
 async function openMedia(){
  const current=await reload();
  if(!current.media?.available)throw new Error(current.media?.message||'Jonli ulanish hozircha mavjud emas.');
  await onConnect();
 }
 async function muteAll(){
  await api('/rooms/'+id+'/mute-all','POST');
  await reload();notice('Talabalarning mikrofon ruxsati olindi.');
 }
 async function toggleHand(){
  const state=interaction.state;
  if(!state)throw new Error('Navbat holati hali olinmadi. Qayta urinib ko‘ring.');
  if(!state.can_raise&&state.can_manage){setInteractionPanel('queue');return;}
  const raised=!state.my_position;
  const result=await interaction.mutate('/hand',{raised});
  notice(raised?'Qo‘l ko‘tarildi. Navbatdagi o‘rningiz: '+result.my_position+'.':'Qo‘l tushirildi. Navbatdan chiqdingiz.');
 }
 async function queueAction(action,data={}){
  await interaction.mutate('/queue',{action,...data});await reload();
  notice(action==='next'?'Navbatdagi qatnashchiga so‘z berildi. U mikrofonini o‘zi yoqadi.':action==='finish'?'Qatnashchining so‘zi yakunlandi.':'Navbat yangilandi.');
 }
 const screenSupported=Boolean(navigator.mediaDevices?.getDisplayMedia);
 const screenAllowed=!detail.ended&&connected&&(canScreen||isScreenShareEnabled)&&(screenSupported||isScreenShareEnabled);
 const screenReason=detail.ended?'Dars yakunlangan':!connected?'Avval jonli darsga ulaning':!canScreen&&!isScreenShareEnabled?'Ekran ulashish uchun o‘qituvchi ruxsati kerak':!screenSupported?'Bu brauzer ekran ulashishni qo‘llamaydi':'';
 const handleBack=()=>{if(connected||recording)setConfirm('leave');else run(leave);};
 const backRef=useRef(handleBack);backRef.current=handleBack;
 useEffect(()=>{
  if(!onRegisterBack)return;
  onRegisterBack(()=>backRef.current());
  return ()=>onRegisterBack(null);
 },[onRegisterBack]);
 return <RoomPresenceProvider room={room} connected={connected}><main id="main-content" className="classroom">
  <PresenceHeader detail={detail} connected={connected} connecting={connecting} busy={busy} activity={interaction.state} notifPermission={managed&&!detail.ended?notifPermission:'unsupported'} onEnableNotifications={enableNotifications} onBack={handleBack} onQueue={()=>setInteractionPanel('queue')} onRefresh={()=>run(async()=>{await reload();await interaction.refresh();notice('Xona holati yangilandi.');})}/>
  {managed&&detail.ended&&mediaCleanupPending&&<section className="card cleanup-warning" role="alert"><Icon name="info"/><p>Dars yopildi. Boshqa qatnashchilarning jonli ulanishlari hali uzilmagan bo‘lishi mumkin.</p><button disabled={busy} onClick={()=>run(retryMediaCleanup)}>Ulanishlarni uzishni takrorlash</button></section>}
  <div className="room-tabs" role="tablist" aria-label="Xona bo‘limlari" onKeyDown={event=>{const tabs=Array.from(event.currentTarget.querySelectorAll('[role=tab]'));const current=tabs.indexOf(document.activeElement);let next;if(event.key==='ArrowRight')next=(current+1)%tabs.length;else if(event.key==='ArrowLeft')next=(current-1+tabs.length)%tabs.length;else if(event.key==='Home')next=0;else if(event.key==='End')next=tabs.length-1;else return;event.preventDefault();tabs[next].focus();tabs[next].click();}}>{[['live','headphones','Jonli xona'],['materials','folder','Yozuvlar'],...(managed?[['management','settings','Boshqaruv']]:[])].map(([value,icon,label])=><button id={'tab-'+value} role="tab" tabIndex={tab===value?0:-1} aria-selected={tab===value} aria-controls={'panel-'+value} key={value} onClick={()=>setTab(value)}><Icon name={icon} size={17}/>{label}</button>)}</div>
  <div role="tabpanel" id="panel-live" aria-labelledby="tab-live" hidden={tab!=='live'}>
   <div className="live-room-grid"><div className="live-room-main">
    <PresenceSpeaker connected={connected} members={detail.members}/>
    {!detail.ended&&(connected||connecting)&&<section className="connection-card"><div className={'connection-symbol'+(connected?' connected-symbol':'')}><Icon name={connected?'wifi':'loader'} size={23} className={connecting?'spin':''}/></div><div><strong>{connected?'Siz jonli darsdasiz':'Ulanish tiklanmoqda…'}</strong><p>{connected?'Mikrofoningizni o‘zingiz boshqarasiz.':'Aloqa qayta tiklanmoqda…'}</p></div>{connected&&<button className={'mic-control '+(isMicrophoneEnabled?'mic-on':'secondary')} title={!canMic&&!isMicrophoneEnabled?'Mikrofon uchun o‘qituvchi ruxsati kerak':''} disabled={busy||(!canMic&&!isMicrophoneEnabled)} onClick={()=>run(()=>toggleMicrophone(localParticipant))}><Icon name={isMicrophoneEnabled?'mic':'micOff'} size={19}/>{isMicrophoneEnabled?'O‘chirish':'Mikrofon'}</button>}</section>}
    <section className="media-section"><div className="section-heading"><h2><Icon name="monitor" size={18}/>Dars ekrani</h2><ScreenShareButton enabled={isScreenShareEnabled} allowed={screenAllowed} busy={busy} reason={screenReason} onShare={()=>run(share)}/></div><ScreenStage><div className="empty-stage"><div className="stage-illustration"><Icon name="monitor" size={43}/><span className="stage-cursor"><Icon name="arrow" size={15}/></span></div><h3>{detail.ended?'Dars yakunlangan':connected?'Ekran ulashilmagan':'Jonli darsga ulaning'}</h3><p>{detail.ended?'Saqlangan yozuvlarni Yozuvlar bo‘limidan topasiz.':connected?'Ekran ulashilganda shu yerda ko‘rinadi.':detail.media?.message||'Ovoz va ekran almashish uchun darsga ulaning.'}</p>{!detail.ended&&!connected&&mediaAvailable&&<button className="connect-cta" disabled={busy||connecting} onClick={()=>run(openMedia)}><Icon name={connecting?'loader':'headphones'} size={22} className={connecting?'spin':''}/>{connecting?'Ulanmoqda…':'Darsga ulanish'}<Icon name="arrow" size={20}/></button>}</div></ScreenStage></section>
    <CameraPanel allowed={managed&&detail.can_camera&&!detail.ended} busy={busy} run={run} onError={setError}/>
    {recording&&<div className="recording-status" role="status"><span className="recording-dot"/>Yozilmoqda <strong>{Math.floor(recordSeconds/60)}:{String(recordSeconds%60).padStart(2,'0')}</strong><button className="text-button" disabled={busy} onClick={()=>run(stopRecording)}><Icon name="stop" size={16}/>Saqlash</button></div>}
    {managed&&!detail.ended&&isScreenShareEnabled&&<div className="recording-controls">{!recording?<button className="secondary" disabled={busy||!connected||Boolean(recordingProblem)} onClick={()=>run(startRecording)}><Icon name="record" size={17}/>Yozuvni boshlash</button>:<button className="secondary" disabled={busy} onClick={()=>run(async()=>{await stopRecording();notice(await sendRecordings());})}><Icon name="send" size={17}/>Yozuvni yakunlash va yuborish</button>}</div>}
    {managed&&recordingProblem&&<p className="inline-hint"><Icon name="info" size={16}/>{recordingProblem}</p>}
    <MediaDiagnostics room={room} recording={recording} connected={connected}/>
   </div><div className="live-room-people"><PresenceParticipants members={detail.members} user={user} connected={connected} managed={managed} queue={interaction.state?.queue||[]} floorId={interaction.state?.floor?.user_id} onManage={()=>setTab('management')}/>{(interaction.state?.floor?.user_id===user.id||interaction.state?.my_position)&&<div className="room-support-note"><Icon name="hand" size={17}/><p>{interaction.state?.floor?.user_id===user.id?'So‘z sizga berildi. Jonli darsga ulanib, mikrofonni o‘zingiz yoqing.':'Navbatdagi o‘rningiz: '+interaction.state.my_position+'. Teacher yoki admin so‘z berishini kuting.'}</p></div>}{interaction.problem&&<div className="activity-error" role="alert"><Icon name="info" size={17}/><p>{interaction.problem}</p><button className="text-button" onClick={interaction.refresh}>Qayta urinish</button></div>}{!screenAllowed&&<div className="screen-permission-note"><Icon name="monitor" size={16}/><span>{screenReason}</span></div>}</div></div>
  </div>
  {visited.materials&&<div role="tabpanel" id="panel-materials" aria-labelledby="tab-materials" hidden={tab!=='materials'} className="materials-panel"><div className="panel-heading"><h2>Materiallar va yozuvlar</h2></div><RecordingLibrary roomId={id} busy={busy} run={run} version={version} members={detail.members} managed={managed} groupLinked={detail.group_linked} target={deliveryTarget} onTargetChange={setDeliveryTarget} notice={notice} onError={setError}/></div>}
  {managed&&visited.management&&<div role="tabpanel" id="panel-management" aria-labelledby="tab-management" hidden={tab!=='management'}>
   <div className="panel-heading"><h2>Xona boshqaruvi</h2></div>
   <RoomLifecycle ended={detail.ended} managed={managed} busy={busy} onReopen={()=>run(reopenLesson)}/>
   <RoomSettings detail={detail} busy={busy} run={run} notice={notice} onInvite={(require_key,hours=24)=>api('/rooms/'+id+'/invite','POST',{require_key,hours})} onRevokeInvite={async()=>{await api('/rooms/'+id+'/invite/revoke','POST');await reload();notice('Taklif yopildi. Yangi odamlar eski havola bilan qo‘shila olmaydi.');}} onAdmin={async value=>{const telegram_id=Number(value);if(!Number.isSafeInteger(telegram_id)||telegram_id<=0)throw new Error('To‘g‘ri Telegram user ID kiriting.');await api('/rooms/'+id+'/admins','POST',{telegram_id,enabled:true});await reload();notice('Administrator tayinlandi.');}} onSelection={selectInTelegram}/>
   <MemberPanel detail={detail} user={user} busy={busy} run={run} onAction={action} onMuteAll={muteAll}/>
   {!detail.ended&&<section className="card end-lesson-card"><div><h3>Darsni yakunlash</h3><p>Barcha qatnashchilar uchun darsni yoping. Yozuvlar va materiallar saqlanadi.</p></div><button className="danger" disabled={busy} onClick={()=>setConfirm('end')}><Icon name="stop" size={17}/>Darsni tugatish</button></section>}
  </div>}
  {detail.ended&&<p className="ended-inline"><Icon name="check" size={17}/>Dars yakunlangan. Materiallar siz uchun ochiq.</p>}
  {connecting&&<div className="reconnecting-banner" role="status"><Icon name="loader" className="spin" size={17}/>Ulanish tiklanmoqda. Ekran ulashishni qayta bosishingiz shart emas.</div>}
  <BottomNavigation busy={busy} screenEnabled={isScreenShareEnabled} screenAllowed={screenAllowed} screenReason={screenReason} onScreen={()=>run(share)} onLeave={()=>setConfirm('leave')} activity={interaction.state} panel={interactionPanel} onChat={()=>setInteractionPanel('chat')} onQueue={()=>setInteractionPanel('queue')} onHand={()=>run(toggleHand)} handDisabled={!interaction.state||detail.ended||interaction.state.ended||interaction.state.floor?.user_id===user.id}/>
  <InteractionDrawer panel={interactionPanel} onClose={()=>setInteractionPanel(null)} activity={interaction} user={user} busy={busy} run={run} onError={setError} onQueueAction={queueAction} onHand={toggleHand} ended={detail.ended}/>
  <HandNotificationStack items={handAlerts} onOpenQueue={key=>{dismissHandAlert(key);setInteractionPanel('queue');}} onDismiss={dismissHandAlert}/>
  <ConfirmationModal open={Boolean(confirm)} title={confirm==='end'?'Darsni yakunlaysizmi?':'Xonadan chiqasizmi?'} busy={busy} error={error} confirmLabel={confirm==='end'?'Darsni tugatish':'Xonadan chiqish'} onCancel={()=>{setError('');setConfirm(null);}} onConfirm={()=>run(async()=>{if(confirm==='end'){await endLesson();setTab('materials');}else{await stopRecording();await room.disconnect();await leave();}setConfirm(null);})}>{confirm==='end'?'Dars barcha qatnashchilar uchun tugaydi. Yozuvlar saqlanadi, yangi takliflar yopiladi.':'Jonli ulanish to‘xtaydi. Yozilayotgan video saqlanadi va darsga keyinroq qaytishingiz mumkin.'}</ConfirmationModal>
 </main></RoomPresenceProvider>;
}
