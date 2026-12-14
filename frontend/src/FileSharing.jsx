import React,{useEffect,useState} from 'react';
import {uploadFile} from './api';
import {recordingFileName} from './recordingParts.js';
import {segmentMetadata,getSegment,removeSegment,downloadRecording,isTelegramMiniApp} from './recordingStorage.js';
import Icon from './ui/Icon';

const MAX_TELEGRAM_BYTES=45*1024*1024;

export default function FileSharing({roomId,run,busy,version,notice,onError}){
 const [items,setItems]=useState([]),[progress,setProgress]=useState(null),[uploading,setUploading]=useState(false),[botLink,setBotLink]=useState('');
 const miniApp=isTelegramMiniApp();
 const actionBusy=busy||uploading;
 const loadLocal=()=>segmentMetadata(roomId).then(setItems);
 useEffect(()=>{loadLocal().catch(problem=>onError?.(problem.message||'Lokal yozuvlarga kirib bo‘lmadi.'));},[version,roomId]);

 async function sendToTelegram(item){
  if(item.blob.size>MAX_TELEGRAM_BYTES){
   throw new Error('Fayl hajmi 45 MiB dan katta. Uni brauzerda ochib yuklab oling.');
  }
  const data=new FormData();
  data.append('file',item.blob,recordingFileName(item));
  if(roomId)data.append('room_id',roomId);
  setUploading(true);
  setProgress({phase:'upload',percent:0});
  try{
   const result=await uploadFile('/recordings/telegram',data,setProgress);
   if(result.bot_link)setBotLink(result.bot_link);
   return result;
  }finally{
   setUploading(false);
   setProgress(null);
  }
 }

 async function download(metadata){
  try{
   const result=await downloadRecording(metadata,{onSendToTelegram:sendToTelegram});
   if(result?.method==='telegram'){
    notice('Yozuv Telegram botdagi shaxsiy chatingizga yuborildi. U yerdan Saqlangan xabarlarga yoki istalgan chatga uzatishingiz mumkin.');
   }else if(result?.method==='share'){
    notice('Yozuvni ulashish oynasi ochildi.');
   }
  }catch(error){
   if(error.name!=='AbortError')throw error;
  }
 }

 async function sendDirect(metadata){
  if(metadata.active)throw new Error('Avval yozuvni to‘xtatib saqlang.');
  const item=await getSegment(metadata.id);
  if(!item)throw new Error('Yozuv topilmadi. Ro‘yxatni yangilang.');
  await sendToTelegram(item);
  notice('Yozuv Telegram botdagi shaxsiy chatingizga yuborildi. U yerdan Saqlangan xabarlarga yoki istalgan chatga uzatishingiz mumkin.');
 }

 const visible=items.filter(item=>!roomId||item.roomId===roomId);
 if(!roomId&&!visible.length)return null;
 return <section className="card file-sharing">
  <div className="section-heading"><h2><Icon name="folder" size={20}/>Lokal yozuvlar</h2><button disabled={actionBusy} className="secondary" onClick={()=>run(loadLocal)}><Icon name="refresh" size={16}/>Yangilash</button></div>
  <p className="selection-hint">{miniApp?'Mini App ichida yuklab olish tugmasi Telegram ulashish oynasini ochadi yoki yozuvni shaxsiy bot chatingizga yuboradi.':'Yozuvlar faqat shu qurilmada saqlanadi. Yuklab olib Telegram ilovasi orqali hajm cheklovisiz ulashishingiz mumkin.'}</p>
  {progress&&<div className="upload-progress" role="status">{progress.phase==='upload'?<><progress max={100} value={progress.percent}/><span>Telegram’ga yuklanmoqda · {progress.percent}%</span></>:<span>Telegram chatingizga yuborilmoqda…</span>}</div>}
  {botLink&&<div className="controls"><button type="button" className="secondary" onClick={()=>{const tg=globalThis.Telegram?.WebApp;if(tg?.openTelegramLink)tg.openTelegramLink(botLink);else window.open(botLink,'_blank','noopener,noreferrer');}}><Icon name="send" size={16}/>Telegram chatda ochish</button></div>}
  {!visible.length&&<p className="empty-hint">Saqlangan lokal yozuv yo‘q.</p>}
  {visible.map(item=><div className="record-row" key={item.id}><span>
   {new Date(item.sessionCreated??item.created).toLocaleString()}{item.sessionId&&<strong> · {item.part}-qism</strong>} · {(item.size/1048576).toFixed(1)} MiB
   {item.durationMs>0&&<small> · {Math.floor(item.durationMs/60000)}:{String(Math.floor(item.durationMs/1000)%60).padStart(2,'0')}</small>}
   {item.active&&<strong role="status"> · Yozilmoqda</strong>}
   {!item.active&&item.state!=='ready'&&<strong> · Yakunlanmagan yozuv — yuklab olib tekshiring.</strong>}
   </span>
   <button disabled={actionBusy||item.active} className="secondary" onClick={()=>run(()=>download(item))}><Icon name={miniApp?'send':'download'} size={16}/>{miniApp?'Telegram’da ulashish / saqlash':'Videoni yuklab olish'}</button>
   {miniApp&&<button disabled={actionBusy||item.active||item.size>MAX_TELEGRAM_BYTES} title={item.size>MAX_TELEGRAM_BYTES?'Bot chegarasi 45 MiB':''} className="secondary" onClick={()=>run(()=>sendDirect(item))}><Icon name="send" size={16}/>Bot chatga yuborish</button>}
   <button className="danger" disabled={actionBusy||item.active} onClick={()=>run(async()=>{await removeSegment(item.id);await loadLocal();notice('Lokal yozuv o‘chirildi.');})}>O‘chirish</button>
  </div>)}
 </section>;
}
