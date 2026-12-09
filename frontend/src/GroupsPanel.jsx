import React,{useEffect,useState} from 'react';
import {api} from './api';
import Icon from './ui/Icon';
import {ConfirmationModal,EmptyState,LoadingSkeleton} from './ui/Feedback';

const statusLabels={
 administrator:'Administrator',
 member:'Oddiy a’zo',
 restricted:'Cheklangan',
 left:'Chiqib ketgan',
 kicked:'Chiqarilgan'
};

export default function GroupsPanel({busy,run,error='',notice,onRefreshRooms}){
 const [data,setData]=useState(null);
 const [loadError,setLoadError]=useState('');
 const [selected,setSelected]=useState({});
 const [confirmLeave,setConfirmLeave]=useState(null);

 function applyPayload(payload){
  setData(payload);
  setSelected(previous=>{
   const next={...previous};
   const defaultRoom=payload.rooms?.find(room=>!room.ended)?.id||payload.rooms?.[0]?.id||'';
   for(const group of payload.groups||[]){
    if(!next[group.chat_id]){
     next[group.chat_id]=group.linked_rooms?.[0]?.id||defaultRoom;
    }
   }
   return next;
  });
 }

 async function load(){
  setLoadError('');
  try{
   applyPayload(await api('/groups'));
  }catch(error){
   setLoadError(error.message||'Guruhlar ro‘yxatini yuklab bo‘lmadi.');
   throw error;
  }
 }

 useEffect(()=>{
  load().catch(()=>{});
 },[]);

 async function syncGroup(chatId){
  const result=await api('/groups/'+chatId+'/sync','POST',{});
  applyPayload(result);
  notice(result.actor_is_admin?'Guruh holati yangilandi.':'Bot bu guruhda faol emas.');
 }

 async function bindRoom(chatId){
  const roomId=selected[chatId];
  if(!roomId)throw new Error('Avval dars xonasini tanlang.');
  const result=await api('/groups/'+chatId+'/bind','POST',{room_id:roomId});
  applyPayload(result);
  await onRefreshRooms?.();
  notice('Guruh dars xonasiga bog‘landi.');
 }

 async function unbindRoom(chatId,roomId){
  const result=await api('/groups/'+chatId+'/unbind','POST',{room_id:roomId});
  applyPayload(result);
  await onRefreshRooms?.();
  notice('Guruh bog‘lanishi uzildi.');
 }

 async function sendInvite(chatId){
  const roomId=selected[chatId];
  if(!roomId)throw new Error('Taklif yuborish uchun xona tanlang.');
  const result=await api('/groups/'+chatId+'/send-invite','POST',{room_id:roomId});
  applyPayload(result);
  notice(`"${result.room_title}" taklifi guruhga yuborildi.`);
 }

 async function leaveGroup(group){
  const result=await api('/groups/'+group.chat_id+'/leave','POST',{});
  applyPayload(result);
  await onRefreshRooms?.();
  setConfirmLeave(null);
  notice(`Bot "${group.title}" guruhidan chiqarildi.`);
 }

 if(!data){
  if(loadError){
   return <main id="main-content" className="dashboard"><div className="card"><EmptyState icon="info" title="Guruhlar yuklanmadi" action={<button onClick={()=>run(load)}>Qayta urinish</button>}>{loadError}</EmptyState></div></main>;
  }
  return <main id="main-content" className="dashboard"><LoadingSkeleton/></main>;
 }

 const groups=data.groups||[];
 const rooms=data.rooms||[];
 const activeRooms=rooms.filter(room=>!room.ended);

 return <main id="main-content" className="dashboard">
  <div className="page-heading">
   <div><h1>Telegram guruhlar<span className="heading-dot">.</span></h1></div>
   <button className="secondary" disabled={busy} onClick={()=>run(load)}><Icon name="refresh" size={16}/>Yangilash</button>
  </div>

  {!groups.length?<div className="card">
   <EmptyState icon="users" title="Bot ulangan guruh topilmadi">
    Botni Telegram guruhingizga qo‘shing va administrator huquqini bering — guruh shu yerda paydo bo‘ladi.
   </EmptyState>
  </div>:<div className="groups-grid">
   {groups.map(group=>{
    const chosenRoom=selected[group.chat_id]||'';
    const canAct=group.is_active&&group.bot_is_admin;
    return <article className={'card group-manage-card'+(!group.is_active?' group-inactive':'')} key={group.chat_id}>
     <div className="section-heading">
      <div className="group-card-title">
       <span className="picker-avatar" aria-hidden="true">{(group.title||'G').slice(0,1).toLocaleUpperCase()}</span>
       <div>
        <h3>{group.title}</h3>
        <small>{group.chat_type==='supergroup'?'Superguruh':'Guruh'}{group.member_count!==null&&group.member_count!==undefined?` · ${group.member_count} a’zo`:''} · ID: {group.chat_id}</small>
       </div>
      </div>
      <span className={group.is_active?(group.bot_is_admin?'linked-badge':'delivery-pending'):'subtle-badge'}>
       {statusLabels[group.bot_status]||group.bot_status}
      </span>
     </div>

     {group.linked_rooms.length>0&&<div className="group-linked-list">
      {group.linked_rooms.map(room=><div className="group-linked-item" key={room.id}>
       <span>{room.title}{room.ended?' (yakunlangan)':''}</span>
       <button className="text-button" disabled={busy} onClick={()=>run(()=>unbindRoom(group.chat_id,room.id))}>Uzish</button>
      </div>)}
     </div>}

     {group.is_active&&<div className="group-room-control">
      <label>Dars xonasi
       <select disabled={busy||!rooms.length} value={chosenRoom} onChange={event=>setSelected(previous=>({...previous,[group.chat_id]:event.target.value}))}>
        {!rooms.length&&<option value="">Xona mavjud emas</option>}
        {rooms.map(room=><option key={room.id} value={room.id}>{room.title}{room.ended?' (yakunlangan)':''}</option>)}
       </select>
      </label>
      <div className="controls">
       <button disabled={busy||!canAct||!chosenRoom} onClick={()=>run(()=>bindRoom(group.chat_id))}>Xonaga bog‘lash</button>
       <button className="secondary" disabled={busy||!canAct||!chosenRoom||!activeRooms.some(room=>room.id===chosenRoom)} onClick={()=>run(()=>sendInvite(group.chat_id))}>
        <Icon name="send" size={16}/>Taklif yuborish
       </button>
      </div>
     </div>}

     <div className="controls group-footer-actions">
      <button className="secondary" disabled={busy} onClick={()=>run(()=>syncGroup(group.chat_id))}>
       <Icon name="refresh" size={15}/>Holatni tekshirish
      </button>
      {group.is_active&&<button className="danger" disabled={busy} onClick={()=>setConfirmLeave(group)}>
       Botni chiqarish
      </button>}
     </div>
    </article>;
   })}
  </div>}

  <ConfirmationModal
   open={Boolean(confirmLeave)}
   title="Botni guruhdan chiqarasizmi?"
   busy={busy}
   error={error}
   confirmLabel="Botni chiqarish"
   onCancel={()=>setConfirmLeave(null)}
   onConfirm={()=>run(()=>leaveGroup(confirmLeave))}
  >
   {confirmLeave?`"${confirmLeave.title}" guruhidan bot chiqariladi va bog‘langan dars xonalari uziladi.`:''}
  </ConfirmationModal>
 </main>;
}
