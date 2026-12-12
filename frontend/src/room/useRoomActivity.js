import {useCallback,useEffect,useRef,useState} from 'react';
import {RoomEvent,ConnectionState} from 'livekit-client';
import {api} from '../api';
import {mergeActivityDelta,mergeMessages,serverActivityEvent} from './activityState';

export default function useRoomActivity(room,roomId,onMembershipChange){
 const [state,setState]=useState(null),[messages,setMessages]=useState([]),[problem,setProblem]=useState(''),[hasMore,setHasMore]=useState(false);
 const alive=useRef(false),current=useRef(null),inflight=useRef(null),queued=useRef(false),reconcile=useRef(onMembershipChange),readPending=useRef(false);
 reconcile.current=onMembershipChange;
 const base='/rooms/'+roomId;
 const refresh=useCallback(async()=>{
  if(!alive.current)return;
  if(inflight.current){queued.current=true;return inflight.current;}
  const task=(async()=>{
   try{
    const since=current.current?.version;
    const next=await api(base+'/activity'+(since!==undefined?'?since_version='+since:''));
    if(!alive.current)return;
    const old=current.current;
    if(old&&next.version<old.version)return;
    if(old&&next.last_read_id<old.last_read_id){queued.current=true;return;}
    if(next.unchanged){
     const merged=mergeActivityDelta(old,next);
     if(!merged)return;
     current.current=merged;
     setProblem('');
     setState(previous=>previous&&previous.version===merged.version&&previous.latest_id===merged.latest_id&&previous.last_read_id===merged.last_read_id&&previous.unread_count===merged.unread_count?previous:merged);
     return;
    }
    current.current=next;
    setProblem('');
    setState(previous=>previous&&previous.version===next.version&&previous.last_read_id===next.last_read_id&&previous.unread_count===next.unread_count&&previous.ended===next.ended&&previous.can_manage===next.can_manage?previous:next);
    setMessages(previous=>mergeMessages(previous,next.messages));
    // A history page may already be loaded; never discard it on a live refresh.
    if(!old)setHasMore(next.has_more);
    if(!old||old.ended!==next.ended||JSON.stringify(old.me)!==JSON.stringify(next.me))reconcile.current?.();
   }catch(error){
    if(!alive.current)return;
    setProblem(error.message||'Xona yangiliklari olinmadi.');
    if([401,403,404].includes(error.status)){current.current=null;setState(null);setMessages([]);queued.current=false;}
   }finally{inflight.current=null;}
  })();
  inflight.current=task;
  await task;
  if(queued.current&&alive.current){queued.current=false;return refresh();}
 },[base]);
 useEffect(()=>{
  alive.current=true;current.current=null;setState(null);setMessages([]);setProblem('');
  let timer,debounce;
  const schedule=()=>{
   clearTimeout(timer);
   timer=setTimeout(async()=>{
    const watchBackground=Boolean(current.current?.can_manage||(typeof Notification!=='undefined'&&Notification.permission==='granted'));
    if(document.visibilityState==='visible'||watchBackground)await refresh();
    if(alive.current)schedule();
   },room.state===ConnectionState.Connected?(document.visibilityState==='visible'?15000:12000):8000);
  };
  const request=()=>{clearTimeout(debounce);debounce=setTimeout(()=>{refresh();},150+Math.floor(Math.random()*600));};
  const event=(payload,participant,kind,topic)=>{if(serverActivityEvent(payload,participant,topic))request();};
  const focus=()=>{if(document.visibilityState==='visible')request();};
  room.on(RoomEvent.DataReceived,event).on(RoomEvent.ConnectionStateChanged,request);
  document.addEventListener('visibilitychange',focus);window.addEventListener('focus',focus);window.addEventListener('online',focus);
  refresh();schedule();
  return()=>{alive.current=false;clearTimeout(timer);clearTimeout(debounce);room.off(RoomEvent.DataReceived,event).off(RoomEvent.ConnectionStateChanged,request);document.removeEventListener('visibilitychange',focus);window.removeEventListener('focus',focus);window.removeEventListener('online',focus);};
 },[room,refresh]);
 const mutate=useCallback(async(path,data)=>{const result=await api(base+path,'POST',data);await refresh();return result;},[base,refresh]);
 const markRead=useCallback(async(through)=>{
  if(readPending.current||!through||through<=(current.current?.last_read_id||0))return;
  readPending.current=true;
  try{
   const result=await api(base+'/chat/read','POST',{through_id:through});
   if(alive.current){setState(previous=>previous?{...previous,last_read_id:Math.max(previous.last_read_id,result.last_read_id),unread_count:previous.latest_id<=result.last_read_id?0:previous.unread_count}:previous);if(current.current)current.current={...current.current,last_read_id:result.last_read_id};}
  }finally{readPending.current=false;}
 },[base]);
 const older=useCallback(async()=>{
  if(!messages.length)return;
  const result=await api(base+'/chat?before='+messages[0].id);
  if(alive.current){setMessages(previous=>mergeMessages(result.messages,previous));setHasMore(result.has_more&&result.messages.length+messages.length<500);}
 },[base,messages]);
 return {state,messages,problem,hasMore,refresh,mutate,markRead,older};
}
