import React,{useEffect,useRef,useState} from 'react';
import {api,uploadFile} from './api';
import {recordingFileName} from './recordingParts.js';
import {segmentMetadata,getSegment,removeSegment,downloadRecording} from './recordingStorage.js';
import {MAX_FILE_BYTES,recordingDeliveryProblem} from './uploadPolicy.js';
import Icon from './ui/Icon';

const targetLabels={all:'Barcha a’zolarga',group:'Bog‘langan guruhga',self:'O‘zimga'};
const statusLabels={sent:'Yetkazildi',failed:'Yuborilmadi',pending:'Kutilmoqda',skipped:'Ruxsat o‘zgargan',unknown:'Natija noma’lum',sending:'Yuborilmoqda'};

export function deliveryNotice(report){
 if(report.complete)return report.delivered+' ta qabul qiluvchiga yuborildi.'+(report.skipped?' Ruxsati o‘zgarganlar chiqarib tashlandi.':'');
 return report.delivered+'/'+report.total+' ta qabul qiluvchiga yuborildi. Qolganlari holatini quyida ko‘ring.';
}
export default function FileSharing({roomId,run,busy,version,members=[],managed=false,groupLinked=false,target='self',onTargetChange,notice,onError}){
 const [items,setItems]=useState([]),[reports,setReports]=useState([]),[file,setFile]=useState(null),[note,setNote]=useState(''),[progress,setProgress]=useState(null),[uploading,setUploading]=useState(false);
 const operationIds=useRef(new WeakMap());
 const actionBusy=busy||uploading;
 const eligible=members.filter(member=>member.telegram_id>0);
 const loadLocal=()=>segmentMetadata(roomId).then(setItems);
 async function loadReports(){if(roomId&&managed)setReports(await api('/rooms/'+roomId+'/deliveries'));}
 useEffect(()=>{loadLocal().catch(problem=>onError?.(problem.message||'Lokal yozuvlarga kirib bo‘lmadi.'));},[version,roomId]);
 useEffect(()=>{
  loadReports().catch(()=>{});
  let last=0;const refresh=()=>{if(document.visibilityState==='visible'&&Date.now()-last>1000){last=Date.now();loadReports().catch(()=>{});}};
  document.addEventListener('visibilitychange',refresh);window.addEventListener('focus',refresh);
  return ()=>{document.removeEventListener('visibilitychange',refresh);window.removeEventListener('focus',refresh);};
 },[version,roomId,managed]);
 async function runUpload(task){
  if(uploading)return;
  setUploading(true);onError?.('');
  try{await task();}catch(problem){onError?.(problem.message||'Fayl yuborilmadi.');}
  finally{setUploading(false);setProgress(null);}
 }
 async function send(blob,name,itemId){
  if(blob.size>MAX_FILE_BYTES)throw new Error('Har bir fayl 45 MiB dan kichik bo‘lishi kerak.');
  const data=new FormData();data.append('file',blob,name);data.append('target',target);data.append('note',note);if(!itemId&&!operationIds.current.has(blob))operationIds.current.set(blob,crypto.randomUUID());data.append('upload_id',itemId||operationIds.current.get(blob));
  setProgress({phase:'upload',percent:0});
  try{
   const result=await uploadFile('/rooms/'+roomId+'/upload',data,setProgress);
   const report=result.delivery;
   if(itemId&&report?.complete&&report.file_available){await removeSegment(itemId);await loadLocal();}
   if(!itemId&&report?.file_available){setFile(null);setNote('');}
   notice(report?deliveryNotice(report):'Fayl Telegram’ga yuborildi.');
   await loadReports();
  }catch(problem){await loadReports().catch(()=>{});throw problem;}
 }
 async function retry(report){
  setProgress({phase:'delivery'});
  const result=await api('/rooms/'+roomId+'/deliveries/'+report.id+'/retry','POST');
  if(result.delivery.complete){await removeSegment(report.id);await loadLocal();}
  await loadReports();notice(deliveryNotice(result.delivery));
 }
 async function sendStored(metadata){
  const problem=recordingDeliveryProblem(metadata);if(problem)throw new Error(problem);
  const item=await getSegment(metadata.id);
  if(!item)throw new Error("Yozuv topilmadi. Ro‘yxatni yangilang.");
  return send(item.blob,recordingFileName(item),item.id);
 }
 async function download(metadata){
  try{await downloadRecording(metadata);}catch(error){if(error.name!=='AbortError')throw error;}
 }
 const visible=items.filter(item=>!roomId||item.roomId===roomId);
 if(!roomId&&!visible.length)return null;
 return <section className="card file-sharing"><div className="section-heading"><h2><Icon name="folder" size={20}/>Fayl va yozuvlarni ulashish</h2>{managed&&<button disabled={actionBusy} className="secondary" onClick={()=>run(loadReports)}><Icon name="refresh" size={16}/>Holatni yangilash</button>}</div>
  {managed&&roomId&&<>
   <label>Kimga yuboriladi?<select disabled={actionBusy} value={target} onChange={event=>onTargetChange(event.target.value)}>
    <option value="self">O‘zimga</option><option value="all">Barcha a’zolarga ({eligible.length} kishi)</option><option value="group" disabled={!groupLinked}>Bog‘langan guruhga{groupLinked?'':' — avval guruhni bog‘lang'}</option>
    {eligible.map(member=><option key={member.id} value={member.id}>{member.name}</option>)}
   </select></label>
   <label className="file-picker">Fayl tanlash · 45 MiB gacha<input type="file" disabled={actionBusy} onChange={event=>{const chosen=event.target.files?.[0];event.target.value='';if(chosen){if(chosen.size>MAX_FILE_BYTES){onError('Fayl 45 MiB dan oshmasin.');return;}setFile(chosen);}}}/></label>
   {file&&<div className="selected-file"><div><strong>{file.name}</strong><small>{(file.size/1048576).toFixed(1)} MiB</small></div><button disabled={actionBusy} className="secondary" onClick={()=>setFile(null)}>Olib tashlash</button></div>}
   <label className="file-note">Izoh (ixtiyoriy)<textarea maxLength={500} rows={2} value={note} disabled={actionBusy} onChange={event=>setNote(event.target.value)} placeholder="Masalan: Bugungi dars uchun material"/></label>
   <button disabled={actionBusy||!file} onClick={()=>runUpload(()=>send(file,file.name))}><Icon name="send" size={17}/>{target==='all'?'Barcha a’zolarga yuborish':'Faylni yuborish'}</button>
  </>}
  {progress&&<div className="upload-progress" role="status">{progress.phase==='upload'?<><progress max={100} value={progress.percent}/><span>Fayl yuklanmoqda · {progress.percent}%</span></>:<span>Telegram’ga yuborilmoqda… Oynani yopmasdan kuting.</span>}</div>}
  {reports.length>0&&<div className="delivery-history"><h3>So‘nggi yuborishlar</h3>
   {reports.map(report=><article className="delivery-report" key={report.id}><div className="section-heading"><div><strong>{report.name}</strong><small>{new Date(report.created).toLocaleString()} · {targetLabels[report.target]||'Tanlangan a’zoga'}</small></div><span className={report.complete?'linked-badge':'delivery-pending'}>{report.processing?'Yuborilmoqda':report.delivered+'/'+report.total+' yetkazildi'}</span></div>
    <details><summary>Qabul qiluvchilar holati</summary><ul className="delivery-recipients">{report.recipients.map((recipient,index)=><li key={index}><b>{recipient.name}</b><span>{statusLabels[recipient.status]}</span>{recipient.message&&recipient.status!=='sent'&&<small>{recipient.message}</small>}</li>)}</ul></details>
    {report.can_retry&&<button disabled={actionBusy} className="secondary" onClick={()=>runUpload(()=>retry(report))}>Faqat yetkazilmaganlarga qayta yuborish</button>}
    {report.unknown>0&&<p className="selection-hint">Ayrim natijalar noma’lum. Takror nusxa yubormaslik uchun avval Telegram’dan tekshiring.</p>}
    {!report.file_available&&!report.processing&&<p className="selection-hint">Telegram’da foydalanish mumkin bo‘lgan nusxa olinmadi. Lokal faylni qayta tanlang.</p>}
   </article>)}
  </div>}
  <h3>Lokal yozuvlar</h3>
  {!visible.length&&<p className="empty-hint">Saqlangan lokal yozuv yo‘q.</p>}
  {visible.map(item=><div className="record-row" key={item.id}><span>
   {new Date(item.sessionCreated??item.created).toLocaleString()}{item.sessionId&&<strong> · {item.part}-qism</strong>} · {(item.size/1048576).toFixed(1)} MiB
   {item.durationMs>0&&<small> · {Math.floor(item.durationMs/60000)}:{String(Math.floor(item.durationMs/1000)%60).padStart(2,'0')}</small>}
   {item.active&&<strong role="status"> · Yozilmoqda</strong>}
   {!item.active&&item.state!=='ready'&&<strong> · Yakunlanmagan yozuv — yuklab olib tekshiring.</strong>}
   {item.size>MAX_FILE_BYTES&&<small> · Bitta fayl. Bot chegarasidan katta; yuklab olib Telegram ilovasi orqali yuboring.</small>}
   </span>
   <button disabled={actionBusy||item.active} className="secondary" onClick={()=>run(()=>download(item))}><Icon name="download" size={16}/>Videoni yuklab olish</button>
   {roomId&&managed&&<button title={recordingDeliveryProblem(item)} disabled={actionBusy||Boolean(recordingDeliveryProblem(item))} onClick={()=>runUpload(()=>sendStored(item))}>{target==='all'?'Barchaga ulashish':'Telegram’ga yuborish'}</button>}
   <button className="danger" disabled={actionBusy||item.active} onClick={()=>run(async()=>{await removeSegment(item.id);await loadLocal();notice('Lokal yozuv o‘chirildi.');})}>O‘chirish</button>
  </div>)}

 </section>;
}
