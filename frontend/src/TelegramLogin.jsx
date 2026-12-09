import React,{useEffect,useRef,useState} from 'react';
import {api} from './api';
import {BROWSER_LOGIN_KEY,readBrowserLogin} from './browserAuth';
import Icon from './ui/Icon';

export default function TelegramLogin({onAuthenticated,disabled=false}){
 const [attempt,setAttempt]=useState(()=>readBrowserLogin(sessionStorage));
 const [busy,setBusy]=useState(false),[problem,setProblem]=useState(''),[message,setMessage]=useState('');
 const checking=useRef(false),lastCheck=useRef(0);
 function forget(){sessionStorage.removeItem(BROWSER_LOGIN_KEY);setAttempt(null);}
 async function begin(){
  if(busy||disabled)return;
  // Open during the click gesture so mobile/desktop popup protection does not block Telegram.
  const popup=window.open('about:blank','_blank');
  if(popup)popup.opener=null;
  setBusy(true);setProblem('');setMessage('');
  try{
   const value=await api('/auth/browser','POST',{});
   sessionStorage.setItem(BROWSER_LOGIN_KEY,JSON.stringify(value));setAttempt(value);
   if(popup)popup.location.replace(value.deep_link);
  }catch(error){popup?.close();setProblem(error.message);}
  finally{setBusy(false);}
 }
 async function complete(manual=false){
  if(disabled||!attempt||checking.current||(!manual&&Date.now()-lastCheck.current<2000))return;
  checking.current=true;lastCheck.current=Date.now();setBusy(true);setProblem('');
  try{
   const result=await api('/auth/browser/complete','POST',{id:attempt.id,verifier:attempt.verifier});
   if(result.status==='pending'){setMessage('Telegram’da tasdiqlang, keyin shu oynaga qayting.');return;}
   forget();await onAuthenticated(result);
  }catch(error){
   setProblem(error.message);
   if([400,401,403,404,410].includes(error.status))forget();
  }finally{checking.current=false;setBusy(false);}
 }
 useEffect(()=>{
  if(!attempt)return;
  const check=()=>{if(document.visibilityState==='visible')complete();};
  document.addEventListener('visibilitychange',check);window.addEventListener('focus',check);
  const timer=setTimeout(()=>{forget();setProblem('Kirish muddati tugadi. Yangidan boshlang.');},Math.max(0,Date.parse(attempt.expires_at)-Date.now()));
  // Also resumes a pending request after a refresh of the original browser tab.
  complete();
  return ()=>{clearTimeout(timer);document.removeEventListener('visibilitychange',check);window.removeEventListener('focus',check);};
 },[attempt]);
 return <div className="telegram-login">
  <p>Oddiy brauzerda ham Telegram hisobingiz orqali kirishingiz mumkin.</p>
  {problem&&<p role="alert" className="error">{problem}</p>}
  {!attempt?<button disabled={busy||disabled} className="telegram-pick" onClick={begin}><Icon name={busy?'loader':'send'} size={18} className={busy?'spin':''}/>{busy?'Telegram ochilmoqda…':'Telegram orqali kirish'}<Icon name="arrow" size={16}/></button>:<>
   <div className="login-match"><span>Brauzer va botdagi raqam bir xil bo‘lsin</span><strong>{attempt.display_code}</strong></div>
   <p>Botda <b>“Kirishni tasdiqlash”</b>ni bosing. Keyin aynan shu brauzer oynasiga qayting — kirish avtomatik yakunlanadi.</p>
   <a className="login-link" href={attempt.deep_link} target="_blank" rel="noopener noreferrer">Telegram’da tasdiqlash</a>
   <div className="controls"><button disabled={busy||disabled} onClick={()=>complete(true)}>{busy?'Tekshirilmoqda…':'Tasdiqladim — kirish'}</button><button className="secondary" disabled={busy||disabled} onClick={()=>{forget();setProblem('');setMessage('');}}>Bekor qilish</button></div>
   {message&&<p role="status">{message}</p>}
   <small>So‘rov 3 daqiqa amal qiladi. Telefon raqami yoki Telegram parolini bu saytga kiritish talab qilinmaydi.</small>
  </>}
 </div>;
}
