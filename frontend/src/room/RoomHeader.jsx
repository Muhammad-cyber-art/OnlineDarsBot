import React from 'react';
import Icon from '../ui/Icon';
import {initials} from '../roomPresentation';

const roleLabels={teacher:'O‘qituvchi',admin:'Admin',student:'Talaba'};

function speakerRole(speaker,members){
 if(!speaker)return '';
 try{
  const meta=JSON.parse(speaker.metadata||'{}');
  if(meta.role&&roleLabels[meta.role])return roleLabels[meta.role];
 }catch{}
 const found=(members||[]).find(m=>String(m.id)===String(speaker.identity));
 return found?roleLabels[found.role]||'':'';
}

export default function RoomHeader({detail,connected,connecting,onlineCount,speaker,busy,onRefresh,onBack,activity,onQueue,notifPermission,onEnableNotifications}){
 const speakerName=speaker?(speaker.name||speaker.identity||'Ishtirokchi'):'';
 const roleLabel=speaker?speakerRole(speaker,detail?.members):'';
 return <section className="room-header"><div className="room-header-meta"><div className="room-header-left">{onBack&&<button className="text-button back-to-rooms" disabled={busy} onClick={onBack}><Icon name="back" size={16}/>Mening darslarim</button>}</div><div className="room-header-right">{notifPermission==='default'&&onEnableNotifications?<button className="text-button" disabled={busy} onClick={onEnableNotifications} title="Qo‘l ko‘tarilganda brauzer bildirishnomasi"><Icon name="bell" size={16}/>Bildirishnomani yoqish</button>:notifPermission==='granted'?<span className="notif-active-badge"><Icon name="bell" size={14}/>Bildirishnoma yoqilgan</span>:null}<button className="icon-button" title="Xona holatini yangilash" aria-label="Xona holatini yangilash" disabled={busy} onClick={onRefresh}><Icon name="refresh" size={18}/></button></div></div>
  <h1>{detail.title}</h1><p className="room-group"><Icon name="users" size={16}/>{detail.telegram_chat_title||'Mustaqil dars xonasi'}</p>
  {connected&&speaker&&<div className="header-speaker-pill" role="status"><span className="header-speaker-avatar">{initials(speakerName)}</span><span><strong>{speakerName}</strong> gapiryapti</span>{roleLabel&&<span className="role-chip">{roleLabel}</span>}</div>}
  <div className="room-statistics"><span className={'connection-pill '+(connected?'is-connected':'')}><span className="live-dot"/>{detail.ended?'Dars yakunlangan':connected?'Jonli efir':connecting?'Qayta ulanmoqda':'Jonli efirga ulanmagan'}</span><span><Icon name="users" size={16}/>{onlineCount===null?'Onlayn soni aniqlanmagan':onlineCount+' onlayn'}</span><button className="queue-statistic" onClick={onQueue}><Icon name="queue" size={16}/>{activity?activity.queue.length+' navbatda':'Navbat yuklanmoqda…'}</button></div>
 </section>;
}
