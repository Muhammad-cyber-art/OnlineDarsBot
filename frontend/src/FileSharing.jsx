import React,{useEffect,useState} from 'react';
import {segmentMetadata,removeSegment,downloadRecording} from './recordingStorage.js';
import Icon from './ui/Icon';

export default function FileSharing({roomId,run,busy,version,notice,onError}){
 const [items,setItems]=useState([]);
 const loadLocal=()=>segmentMetadata(roomId).then(setItems);
 useEffect(()=>{loadLocal().catch(problem=>onError?.(problem.message||'Lokal yozuvlarga kirib bo‘lmadi.'));},[version,roomId]);
 async function download(metadata){
  try{await downloadRecording(metadata);}catch(error){if(error.name!=='AbortError')throw error;}
 }
 const visible=items.filter(item=>!roomId||item.roomId===roomId);
 if(!roomId&&!visible.length)return null;
 return <section className="card file-sharing">
  <div className="section-heading"><h2><Icon name="folder" size={20}/>Lokal yozuvlar</h2><button disabled={busy} className="secondary" onClick={()=>run(loadLocal)}><Icon name="refresh" size={16}/>Yangilash</button></div>
  <p className="selection-hint">Yozuvlar faqat shu qurilmada saqlanadi. Yuklab olib Telegram ilovasi orqali hajm cheklovisiz ulashishingiz mumkin.</p>
  {!visible.length&&<p className="empty-hint">Saqlangan lokal yozuv yo‘q.</p>}
  {visible.map(item=><div className="record-row" key={item.id}><span>
   {new Date(item.sessionCreated??item.created).toLocaleString()}{item.sessionId&&<strong> · {item.part}-qism</strong>} · {(item.size/1048576).toFixed(1)} MiB
   {item.durationMs>0&&<small> · {Math.floor(item.durationMs/60000)}:{String(Math.floor(item.durationMs/1000)%60).padStart(2,'0')}</small>}
   {item.active&&<strong role="status"> · Yozilmoqda</strong>}
   {!item.active&&item.state!=='ready'&&<strong> · Yakunlanmagan yozuv — yuklab olib tekshiring.</strong>}
   </span>
   <button disabled={busy||item.active} className="secondary" onClick={()=>run(()=>download(item))}><Icon name="download" size={16}/>Videoni yuklab olish</button>
   <button className="danger" disabled={busy||item.active} onClick={()=>run(async()=>{await removeSegment(item.id);await loadLocal();notice('Lokal yozuv o‘chirildi.');})}>O‘chirish</button>
  </div>)}
 </section>;
}
