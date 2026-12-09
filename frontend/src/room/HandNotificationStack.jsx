import React from 'react';
import Icon from '../ui/Icon';

export default function HandNotificationStack({items,onOpenQueue,onDismiss}){
 if(!items?.length)return null;
 return <div className="hand-toast-region" aria-live="polite" aria-label="Qo‘l ko‘tarish bildirishnomalari">
  {items.map(item=><article className="hand-toast" key={item.key} role="status">
   <span className="hand-toast-icon"><Icon name="hand" size={20}/></span>
   <div className="hand-toast-body">
    <strong>{item.name} qo‘l ko‘tardi</strong>
    <small>So‘z navbatiga qo‘shildi</small>
   </div>
   <div className="hand-toast-actions">
    <button className="secondary" onClick={()=>onOpenQueue(item.key)}>Navbat</button>
    <button className="icon-button" title="Yopish" aria-label="Bildirishnomani yopish" onClick={()=>onDismiss(item.key)}><Icon name="x" size={16}/></button>
   </div>
  </article>)}
 </div>;
}
