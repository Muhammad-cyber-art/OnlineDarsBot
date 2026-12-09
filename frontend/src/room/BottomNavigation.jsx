import React from 'react';
import Icon from '../ui/Icon';

export default function BottomNavigation({busy,screenEnabled,screenAllowed,screenReason,onScreen,onLeave,activity,onChat,onQueue,onHand,handDisabled,panel}){
 return <nav className="bottom-navigation" aria-label="Dars amallari"><div className="bottom-navigation-inner">
  <button className={'bottom-action'+(panel==='chat'?' bottom-active':'')} onClick={onChat} aria-expanded={panel==='chat'} aria-label={'Chat'+(activity?.unread_count?', '+activity.unread_count+' ta o‘qilmagan xabar':'')}><span className="navigation-icon"><Icon name="chat" size={23}/>{activity?.unread_count>0&&<b className="navigation-badge">{activity.unread_count>99?'99+':activity.unread_count}</b>}</span><span>Chat</span></button>
  <button className={'bottom-action'+(panel==='queue'?' bottom-active':'')} onClick={onQueue} aria-expanded={panel==='queue'}><span className="navigation-icon"><Icon name="queue" size={23}/>{activity?.queue.length>0&&<b className="navigation-badge queue-badge">{activity.queue.length}</b>}</span><span>Navbat</span>{activity?.my_position&&<small>O‘rningiz: {activity.my_position}</small>}</button>
  <button className={'bottom-action hand-action'+(activity?.my_position?' hand-raised':'')} disabled={busy||handDisabled} onClick={onHand} aria-pressed={Boolean(activity?.my_position)} title={handDisabled?'Dars yopilgan yoki hozir so‘z sizda':'Qo‘lni ko‘tarish yoki tushirish'}><span className="hand-circle"><Icon name="hand" size={27}/></span><span>{activity&&!activity.can_raise&&activity.can_manage?'Navbat boshqaruvi':activity?.my_position?'Qo‘lni tushirish':'Qo‘l ko‘tarish'}</span></button>
  <button className={'bottom-action'+(screenEnabled?' bottom-active':'')} disabled={busy||!screenAllowed} title={screenReason||'Ekranni ulashish'} aria-pressed={screenEnabled} onClick={onScreen}><Icon name="monitor" size={23}/><span>{screenEnabled?'Ekranni to‘xtatish':'Ekran ulashish'}</span></button>
  <button className="bottom-action exit-action" disabled={busy} onClick={onLeave}><span className="exit-circle"><Icon name="exit" size={22}/></span><span>Chiqish</span></button>
 </div></nav>;
}
