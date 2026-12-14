import React,{useState,useEffect,useRef,lazy,Suspense} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import {api,setSession} from './api';
import Dashboard from './Dashboard';
import GroupsPanel from './GroupsPanel';
import AppShell from './ui/AppShell';
import Icon from './ui/Icon';
import {Toast,LoadingSkeleton} from './ui/Feedback';

const LiveClassroom=lazy(()=>import('./LiveClassroom'));

function App(){
 const [user,setUser]=useState(null),[rooms,setRooms]=useState([]),[detail,setDetail]=useState(null),[connection,setConnection]=useState(null);
 const [error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 const [view,setView]=useState('rooms');
 const [navigationRequest,setNavigationRequest]=useState(null);
 function navigate(value){
  setView(value);
  if(detail&&value!=='groups')setNavigationRequest({section:value==='recordings'?'materials':'live'});
 }
 const actionRunning=useRef(false),roomBackAction=useRef(null);
 const [bootReady,setBootReady]=useState(false),[roomSyncVersion,setRoomSyncVersion]=useState(0);
 const registerRoomBack=useRef(fn=>{roomBackAction.current=fn;}).current;
 async function run(action){
  if(actionRunning.current)return;
  actionRunning.current=true;setBusy(true);setError('');setNotice('');
  try{return await action();}catch(problem){setError(problem.message||'Amal bajarilmadi. Qayta urinib ko‘ring.');}
  finally{actionRunning.current=false;setBusy(false);}
 }
 async function refresh(){
  const [result,me]=await Promise.all([api('/rooms'),sessionStorage.getItem('session')?api('/auth/me').catch(()=>null):Promise.resolve(null)]);
  if(me?.user){setUser(me.user);sessionStorage.setItem('profile',JSON.stringify(me.user));}
  setRooms(result);
 }
 function accept(auth){setSession(auth.token);setUser(auth.user);sessionStorage.setItem('profile',JSON.stringify(auth.user));}
 async function enter(id){
  const room=await api('/rooms/'+id);
  setConnection(null);setDetail(room);setView('rooms');setNavigationRequest(null);
  history.replaceState(null,'',location.pathname+'?room='+id);
 }
 async function leave(){
  setConnection(null);setDetail(null);setView('rooms');history.replaceState(null,'',location.pathname);await refresh();
 }
 function backToRooms(){
  if(detail&&roomBackAction.current)roomBackAction.current();
  else if(detail)run(leave);
  else setView('rooms');
 }
 useEffect(()=>{
  const back=window.Telegram?.WebApp?.BackButton;
  if(!back)return;
  const active=Boolean(detail)||view!=='rooms';
  if(!active){back.hide();return;}
  const onBack=()=>{
   if(view==='groups'||(!detail&&view!=='rooms')){setView('rooms');return;}
   backToRooms();
  };
  back.onClick(onBack);back.show();
  return()=>{back.offClick(onBack);back.hide();};
 },[detail,view]);
 useEffect(()=>{run(async()=>{
  const telegram=window.Telegram?.WebApp;telegram?.ready();telegram?.expand();
  const params=new URLSearchParams(location.search),code=params.get('login'),roomId=params.get('room');
  if(code)history.replaceState(null,'',location.pathname+(roomId?'?room='+roomId:''));
  if(code||telegram?.initData)accept(await api(code?'/auth/desktop':'/auth/telegram','POST',code?{code}:{init_data:telegram.initData}));
  else if(sessionStorage.getItem('profile')){
   try{setUser(JSON.parse(sessionStorage.getItem('profile')));}catch{sessionStorage.removeItem('profile');}
  }
  if(sessionStorage.getItem('session')){
   try{
    if(!code&&!telegram?.initData){
     const me=await api('/auth/me');
     if(me?.user){setUser(me.user);sessionStorage.setItem('profile',JSON.stringify(me.user));}
    }
    await refresh();
   }catch(problem){if([401,403].includes(problem.status)){setSession('');setUser(null);sessionStorage.removeItem('profile');throw new Error('Sessiya tugagan. Telegram orqali qayta kiring.');}throw problem;}
   if(roomId){
    try{await enter(roomId);}catch(problem){history.replaceState(null,'',location.pathname);throw problem;}
   }
  }
 }).finally(()=>setBootReady(true));},[]);
 function logout(){
  setConnection(null);setDetail(null);setSession('');setUser(null);setRooms([]);
  sessionStorage.removeItem('profile');history.replaceState(null,'',location.pathname);
 }
  return <AppShell user={user} busy={busy} inRoom={Boolean(detail)} view={view} onView={navigate} onBackToRooms={backToRooms} onLogout={logout}>
  <div className="toast-region"><Toast message={error} type="error" onClose={()=>setError('')}/><Toast message={notice} onClose={()=>setNotice('')}/></div>
  {busy&&<div className="busy-indicator" role="status"><Icon name="loader" className="spin" size={15}/>Bajarilmoqda…</div>}
  {detail&&user?<>
   <div hidden={view==='groups'}><Suspense fallback={<main id="main-content" className="classroom"><LoadingSkeleton/></main>}><LiveClassroom detail={detail} user={user} connection={connection} navigationRequest={navigationRequest} roomSyncVersion={roomSyncVersion} onRegisterBack={registerRoomBack} onSectionChange={section=>setView(previous=>previous==='groups'?'groups':section==='materials'?'recordings':'rooms')} busy={busy} run={run} leave={leave} error={error} setError={setError} notice={setNotice} onConnect={async()=>setConnection(await api('/rooms/'+detail.id+'/token','POST'))} onFatal={()=>setConnection(null)}/></Suspense></div>
   {view==='groups'&&user.is_teacher&&<GroupsPanel busy={busy} run={run} error={error} notice={setNotice} onRefreshRooms={async()=>{await refresh();setRoomSyncVersion(value=>value+1);}}/>}
  </>:<Dashboard user={user} rooms={rooms} busy={busy} bootReady={bootReady} view={view} run={run} accept={accept} refresh={refresh} enter={enter} error={error} notice={setNotice} onError={setError}/>}
 </AppShell>;
}

createRoot(document.getElementById('root')).render(<App/>);
