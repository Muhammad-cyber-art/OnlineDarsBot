import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import Icon from '../ui/Icon';
import {EmptyState,LoadingSkeleton} from '../ui/Feedback';
import {canMarkChatRead} from './activityState';

export function QueuePanel({state,user,busy,onAction,onHand}){
 const managed=state.can_manage;
 const activeSpeakers=Array.isArray(state.speakers)&&state.speakers.length?state.speakers:(state.floor?[state.floor]:[]);
 const hasMyFloor=Boolean(state.has_floor||activeSpeakers.some(person=>person.user_id===user.id));
 return <div className="queue-panel">
  {activeSpeakers.map(person=><section className="floor-card" key={person.user_id}><span className="eyebrow"><Icon name="mic" size={15}/>SO‘Z BERILGAN</span><h3>{person.name}{person.user_id===user.id?' (siz)':''}</h3><p>{person.user_id===user.id?'Mikrofon ruxsati berildi. Jonli xonada mikrofonni o‘zingiz yoqing.':'Mikrofon ruxsati faol. Boshqalar bilan bir vaqtda muhokama qilishi mumkin.'}</p>{managed&&!state.ended&&<button className="secondary" disabled={busy} onClick={()=>onAction('finish',{user_id:person.user_id})}><Icon name="check" size={16}/>So‘zni yakunlash</button>}</section>)}
  {state.my_position&&<p className="my-queue-position" role="status"><Icon name="hand" size={18}/>Navbatdagi o‘rningiz: <strong>{state.my_position}</strong></p>}
  {state.queue.length?<ol className="queue-list">{state.queue.map((person,index)=><li key={person.user_id}><span className="queue-number">{index+1}</span><div><strong>{person.name}{person.user_id===user.id?' (siz)':''}</strong><small>So‘z kutmoqda</small></div>{managed&&!state.ended&&<div className="controls"><button className="secondary" aria-label={person.name+'ga so‘z berish'} title="Boshqalarni o‘chirmasdan so‘z berish" disabled={busy} onClick={()=>onAction('grant',{user_id:person.user_id})}><Icon name="mic" size={15}/>So‘z berish</button><button className="icon-button" aria-label={person.name+'ni navbatdan olish'} title="Navbatdan olish" disabled={busy} onClick={()=>onAction('dismiss',{user_id:person.user_id})}><Icon name="x" size={17}/></button></div>}</li>)}</ol>:<EmptyState icon="hand" title="Navbat hozir bo‘sh">Savolingiz bo‘lsa qo‘l ko‘taring.</EmptyState>}
  {!state.ended&&<div className="queue-actions">{managed&&<><button disabled={busy||!state.queue.length} onClick={()=>onAction(activeSpeakers.length?'grant':'next',activeSpeakers.length?{user_id:state.queue[0].user_id}:{})}><Icon name="mic" size={17}/>Navbatdagiga so‘z berish</button>{state.queue.length>0&&<button className="secondary" disabled={busy} onClick={()=>onAction('clear')}>Navbatni tozalash</button>}</>}{state.can_raise&&!hasMyFloor&&<button className={state.my_position?'secondary':''} disabled={busy} onClick={onHand}><Icon name="hand" size={18}/>{state.my_position?'Navbatdan chiqish':'Qo‘l ko‘tarish'}</button>}</div>}
 </div>;
}

export function ChatPanel({activity,user,busy,run,onError,ended}){
 const {state,messages,markRead,older,hasMore,mutate}=activity;
 const [draft,setDraft]=useState(''),[atBottom,setAtBottom]=useState(true),[visible,setVisible]=useState(()=>typeof document!=='undefined'&&document.visibilityState==='visible');
 const list=useRef(null),submission=useRef(null),last=messages.at(-1)?.id,previousLatest=useRef(null),paging=useRef(null);
 useEffect(()=>{const update=()=>setVisible(document.visibilityState==='visible');document.addEventListener('visibilitychange',update);return()=>document.removeEventListener('visibilitychange',update);},[]);
 useLayoutEffect(()=>{
  if(!list.current)return;
  if(paging.current){list.current.scrollTop+=list.current.scrollHeight-paging.current.height;paging.current=null;return;}
  if(atBottom&&last!==previousLatest.current)list.current.scrollTop=list.current.scrollHeight;
  previousLatest.current=last;
 },[messages,atBottom,last]);
 useEffect(()=>{
  if(canMarkChatRead({panel:'chat',visible,atBottom,latestId:state.latest_id,lastReadId:state.last_read_id}))markRead(state.latest_id).catch(error=>onError(error.message));
 },[visible,atBottom,state.latest_id,state.last_read_id,markRead]);
 async function send(){
  const text=draft.trim();if(!text)return;
  if(!submission.current||submission.current.text!==text)submission.current={text,client_id:crypto.randomUUID()};
  await mutate('/chat',submission.current);setDraft('');submission.current=null;setAtBottom(true);
 }
 return <div className="chat-panel"><div className="chat-messages" ref={list} role="log" aria-label="Xona xabarlari" aria-live="polite" onScroll={event=>setAtBottom(event.currentTarget.scrollHeight-event.currentTarget.scrollTop-event.currentTarget.clientHeight<40)}>
  {hasMore&&<button className="text-button history-button" disabled={busy} onClick={()=>run(async()=>{paging.current={height:list.current.scrollHeight};try{await older();}catch(error){paging.current=null;throw error;}})}><Icon name="clock" size={15}/>Oldingi xabarlar</button>}
  {!messages.length&&<EmptyState icon="chat" title="Suhbatni boshlang">Dars haqida savol yoki fikringizni yozing.</EmptyState>}
  {messages.map(message=><article className={'chat-message'+(message.user_id===user.id?' chat-own':'')} key={message.id}><div><strong>{message.name}</strong><time dateTime={message.created_at}>{new Date(message.created_at).toLocaleTimeString('uz-UZ',{hour:'2-digit',minute:'2-digit'})}</time></div><p>{message.text}</p></article>)}
 </div>{!atBottom&&<button className="new-message-button secondary" onClick={()=>{if(list.current)list.current.scrollTop=list.current.scrollHeight;setAtBottom(true);}}>Eng yangi xabarlarga<Icon name="down" size={16}/></button>}
 {ended?<p className="chat-ended"><Icon name="info" size={16}/>Dars tugagan. Chat tarixini o‘qishingiz mumkin.</p>:<form className="chat-compose" onSubmit={event=>{event.preventDefault();run(send);}}><label><span className="sr-only">Xabar matni</span><textarea value={draft} maxLength={2000} rows={3} disabled={busy} placeholder="Xabar yozing…" onChange={event=>setDraft(event.target.value)} onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();if(!busy)run(send);}}}/></label><div><small>{draft.length}/2000 · Shift + Enter — yangi qator</small><button type="submit" disabled={busy||!draft.trim()}><Icon name="send" size={17}/>Yuborish</button></div></form>}
 </div>;
}

export default function InteractionDrawer({panel,onClose,activity,user,busy,run,onError,onQueueAction,onHand,ended}){
 const dialog=useRef(null),close=useRef(onClose);close.current=onClose;
 const [actionError,setActionError]=useState('');
 const localRun=operation=>run(async()=>{setActionError('');try{return await operation();}catch(error){setActionError(error.message);throw error;}});
 useEffect(()=>{
  if(!panel)return;
  const element=dialog.current,previous=document.activeElement;
  element.showModal();const cancel=event=>{event.preventDefault();close.current();};
  element.addEventListener('cancel',cancel);
  return()=>{element.removeEventListener('cancel',cancel);element.close();previous?.focus();};
 },[panel]);
 if(!panel)return null;
 return <dialog ref={dialog} className="interaction-drawer" aria-labelledby="interaction-title"><div className="drawer-heading"><div><h2 id="interaction-title"><Icon name={panel==='chat'?'chat':'queue'} size={22}/>{panel==='chat'?'Xona chati':'So‘z navbati'}</h2></div><button className="icon-button" title="Panelni yopish" aria-label="Panelni yopish" onClick={onClose}><Icon name="x"/></button></div>
  {activity.problem&&<div className="activity-error" role="alert"><Icon name="info" size={18}/><p>{activity.problem}</p><button className="text-button" onClick={activity.refresh}>Qayta urinish</button></div>}
  {actionError&&<p className="activity-error" role="alert">{actionError}</p>}
  {activity.state?(panel==='chat'?<ChatPanel activity={activity} user={user} busy={busy} run={localRun} onError={message=>{setActionError(message);onError(message);}} ended={ended||activity.state.ended}/>:<QueuePanel state={activity.state} user={user} busy={busy} onAction={(action,data)=>localRun(()=>onQueueAction(action,data))} onHand={()=>localRun(onHand)}/>):!activity.problem&&<LoadingSkeleton/>}
 </dialog>;
}
