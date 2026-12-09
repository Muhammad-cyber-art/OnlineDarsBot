import React,{useEffect,useRef,useState} from 'react';
import {startMediaDiagnosis} from './mediaDiagnostics.js';
export default function MediaDiagnostics({room,recording,connected}){
 const [running,setRunning]=useState(false),[elapsed,setElapsed]=useState(0),[report,setReport]=useState(''),[message,setMessage]=useState('');
 const job=useRef(null),recordingNow=useRef(recording);recordingNow.current=recording;
 useEffect(()=>()=>job.current?.cancel(),[]);
 function begin(){
  setReport('');setMessage('');setElapsed(0);setRunning(true);
  job.current=startMediaDiagnosis(room,{recording:()=>recordingNow.current,onTick:setElapsed,
   onComplete:value=>{setReport(JSON.stringify(value,null,2));setRunning(false);}});
 }
 async function copy(){
  try{await navigator.clipboard.writeText(report);setMessage('Natija nusxalandi.');}
  catch{setMessage('Quyidagi matnni belgilab nusxalang.');}
 }
 return <details className="card media-diagnostics"><summary>Ulanishni tekshirish</summary>
  <p>Uzilish paytida 45 soniyalik tekshiruvni ishga tushiring. Ekran va ovoz yozib olinmaydi; texnik natija faqat shu brauzerda qoladi.</p>
  <div className="controls"><button disabled={!connected||running} onClick={begin}>Uzilishni o‘lchash</button>
   {running&&<button className="secondary" onClick={()=>job.current?.stop()}>Tekshiruvni yakunlash</button>}</div>
  {running&&<p role="status">Tekshirilmoqda: {elapsed}/45 soniya. Darsni odatdagidek davom ettiring.</p>}
  {report&&<><button onClick={copy}>Natijani nusxalash</button><textarea readOnly rows={12} value={report} aria-label="Ulanish tekshiruvi natijasi"/></>}
  {message&&<p role="status">{message}</p>}
 </details>;
}
