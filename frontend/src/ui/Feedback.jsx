import React,{useEffect,useRef} from 'react';
import Icon from './Icon';

export function EmptyState({icon='users',title,children,action}){
 return <div className="empty-state"><span className="empty-icon"><Icon name={icon} size={28}/></span><h3>{title}</h3>{children&&<p>{children}</p>}{action}</div>;
}
export function LoadingSkeleton(){return <div className="loading-skeleton" role="status" aria-label="Yuklanmoqda"><span className="skeleton-line"/><span className="skeleton-line short"/>{[1,2,3].map(i=><div className="skeleton-row" key={i}><i/><span/></div>)}<span className="sr-only">Yuklanmoqda…</span></div>;}

export function ConfirmationModal({open,title,children,onCancel,onConfirm,confirmLabel='Tasdiqlash',cancelLabel='Qolish',icon='exit',busy=false,error=''}){
 const ref=useRef(null),confirmRef=useRef(onConfirm),cancelRef=useRef(onCancel),busyRef=useRef(busy);confirmRef.current=onConfirm;cancelRef.current=onCancel;busyRef.current=busy;
 useEffect(()=>{
  if(!open)return;
  const dialog=ref.current,previous=document.activeElement;
  dialog.showModal();
  const cancel=event=>{event.preventDefault();if(!busyRef.current)cancelRef.current();};
  dialog.addEventListener('cancel',cancel);
  return ()=>{dialog.removeEventListener('cancel',cancel);dialog.close();previous?.focus();};
 },[open]);
 if(!open)return null;
 return <dialog ref={ref} className="confirmation-modal" aria-labelledby="confirm-title">
  <div className="modal-icon"><Icon name={icon} size={26}/></div><h2 id="confirm-title">{title}</h2><p>{children}</p>
  {error&&<p className="activity-error" role="alert">{error}</p>}
  <div className="modal-actions"><button autoFocus className="secondary" disabled={busy} onClick={onCancel}>{cancelLabel}</button><button className="danger-solid" disabled={busy} onClick={()=>confirmRef.current()}>{busy?'Bajarilmoqda…':confirmLabel}<Icon name="arrow" size={17}/></button></div>
 </dialog>;
}

export function Toast({message,type='success',onClose}){
 const closeRef=useRef(onClose);closeRef.current=onClose;
 useEffect(()=>{if(!message||type==='error')return;const timer=setTimeout(()=>closeRef.current(),7000);return()=>clearTimeout(timer);},[message,type]);
 if(!message)return null;
 return <div className={'toast toast-'+type} role={type==='error'?'alert':'status'}><Icon name={type==='error'?'info':'check'} size={21}/><span>{message}</span><button className="icon-button" title="Xabarni yopish" aria-label="Xabarni yopish" onClick={onClose}><Icon name="x" size={18}/></button></div>;
}
