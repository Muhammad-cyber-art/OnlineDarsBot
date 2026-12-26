import {recordingFileName,compareRecordings} from './recordingParts.js';
let database;
const active=new Set();
const validId=id=>typeof id==='string'&&/^[A-Za-z0-9-]{1,80}$/.test(id);
export function recordingMetadata(item){
 return {id:item.id,roomId:item.roomId,created:item.created,size:item.blob?.size??item.size??0,
  storage:item.storage||'legacy',state:item.state||'ready',mime:item.mime||item.blob?.type||'video/webm',
  chunks:item.chunks||0,durationMs:item.durationMs||0,mediaMode:item.mediaMode||'',
  sessionId:item.sessionId||'',sessionCreated:item.sessionCreated??item.created,part:item.part||1};
}
function openDatabase(){
 if(!database)database=new Promise((resolve,reject)=>{
  const request=indexedDB.open('lesson-recordings',3);let blocked=false;
  request.onupgradeneeded=()=>{
   const db=request.result;
   if(!db.objectStoreNames.contains('segments'))db.createObjectStore('segments',{keyPath:'id'});
   if(!db.objectStoreNames.contains('metadata')){
    const store=db.createObjectStore('metadata',{keyPath:'id'});store.createIndex('roomId','roomId');
    const cursor=request.transaction.objectStore('segments').openCursor();
    cursor.onsuccess=()=>{const row=cursor.result;if(row){store.put(recordingMetadata(row.value));row.continue();}};
   }
   if(!db.objectStoreNames.contains('chunks')){
    const store=db.createObjectStore('chunks',{keyPath:['recordingId','index']});store.createIndex('recordingId','recordingId');
   }
  };
  request.onblocked=()=>{blocked=true;database=null;reject(new Error('Yozuvlar xotirasini yangilash uchun shu saytning boshqa eski oynalarini yoping.'));};
  request.onerror=()=>{database=null;reject(request.error);};
  request.onsuccess=()=>{
   const db=request.result;if(blocked){db.close();return;}
   db.onversionchange=()=>{db.close();database=null;};resolve(db);
  };
 });
 return database;
}
async function transaction(store,mode,action){
 const db=await openDatabase();
 return new Promise((resolve,reject)=>{
  const tx=db.transaction(store,mode),request=action(tx.objectStore(store),tx);
  tx.oncomplete=()=>resolve(request?.result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error('Storage transaction aborted'));
 });
}
const putMetadata=metadata=>transaction('metadata','readwrite',store=>store.put(metadata));
export async function segmentMetadata(roomId){
 const rows=await transaction('metadata','readonly',s=>roomId?s.index('roomId').getAll(roomId):s.getAll());
 return rows.map(row=>({...recordingMetadata(row),active:active.has(row.id)})).sort(compareRecordings);
}
async function directory(storage=globalThis.navigator?.storage){
 const root=await storage.getDirectory();return root.getDirectoryHandle('lesson-recordings',{create:true});
}
export async function* recordingChunks(metadata){
 for(let index=0;index<metadata.chunks;index++){
  const row=await transaction('chunks','readonly',s=>s.get([metadata.id,index]));
  if(!row)throw new Error('Yozuv ma’lumotining bir qismi topilmadi. Lokal nusxani o‘chirmang.');
  yield row.blob;
 }
}
export async function getSegment(id){
 const metadata=await transaction('metadata','readonly',s=>s.get(id));
 if(!metadata)return transaction('segments','readonly',s=>s.get(id));
 if(active.has(id))throw new Error('Avval yozuvni to‘xtatib saqlang.');
 if(metadata.storage==='opfs'){
  if(!validId(id))throw new Error('Yozuv identifikatori noto‘g‘ri.');
  const folder=await directory(),handle=await folder.getFileHandle(id+'.webm');
  const file=await handle.getFile();return {...metadata,size:file.size,blob:file};
 }
 if(metadata.storage==='chunks'){
  const parts=[];for await(const blob of recordingChunks(metadata))parts.push(blob);
  return {...metadata,blob:new Blob(parts,{type:metadata.mime||'video/webm'})};
 }
 return transaction('segments','readonly',s=>s.get(id));
}
export async function segments(){
 const list=await segmentMetadata(),result=[];
 for(const row of list)if(!row.active)result.push(await getSegment(row.id));
 return result.filter(Boolean);
}
export async function removeSegment(id){
 if(active.has(id))throw new Error('Yozilayotgan videoni o‘chirib bo‘lmaydi.');
 const metadata=await transaction('metadata','readonly',s=>s.get(id));
 if(metadata?.storage==='opfs'){
  if(!validId(id))throw new Error('Yozuv identifikatori noto‘g‘ri.');
  try{await (await directory()).removeEntry(id+'.webm');}catch(error){if(error.name!=='NotFoundError')throw error;}
 }
 await deleteStored(id);
}
// One transaction must remove the manifest, legacy Blob and fallback data together.
async function deleteStored(id){
 const db=await openDatabase();
 return new Promise((resolve,reject)=>{
  const tx=db.transaction(['metadata','segments','chunks'],'readwrite');
  tx.objectStore('metadata').delete(id);tx.objectStore('segments').delete(id);
  const request=tx.objectStore('chunks').index('recordingId').openCursor(id);
  request.onsuccess=()=>{const row=request.result;if(row){row.delete();row.continue();}};
  tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
 });
}
class WorkerDisk {
 constructor(){this.worker=new Worker(new URL('./recordingWriter.worker.js',import.meta.url),{type:'module'});this.pending=new Map();this.sequence=0;
  this.worker.onmessage=({data})=>{const job=this.pending.get(data.id);if(!job)return;clearTimeout(job.timer);this.pending.delete(data.id);
   if(data.ok)job.resolve();else job.reject(Object.assign(new Error(data.message),{name:data.name}));};
  this.worker.onerror=()=>this.fail(new Error('Diskka yozish jarayoni to‘xtadi.'));
 }
 fail(error){for(const job of this.pending.values()){clearTimeout(job.timer);job.reject(error);}this.pending.clear();}
 request(operation,extra={},transfer=[]){
  return new Promise((resolve,reject)=>{
   const id=++this.sequence,timer=setTimeout(()=>{this.pending.delete(id);reject(new Error('Diskka yozish javob bermadi.'));},15000);
   this.pending.set(id,{resolve,reject,timer});
   try{this.worker.postMessage({id,operation,...extra},transfer);}catch(error){clearTimeout(timer);this.pending.delete(id);reject(error);}
  });
 }
 async open(id){await this.request('open',{recordingId:id});}
 async append(blob){const buffer=await blob.arrayBuffer();await this.request('append',{buffer},[buffer]);}
 async close(){try{await this.request('close');}finally{this.worker.terminate();this.fail(new Error('Disk yozuvi yopildi.'));}}
 abort(){this.worker.terminate();this.fail(new Error('Disk yozuvi bekor qilindi.'));}
}
export async function createRecordingStore(item,{diskFactory,preferDisk=true}={}){
 if(!validId(item.id))throw new Error('Yozuv identifikatori noto‘g‘ri.');
 const metadata={...recordingMetadata(item),state:'recording',size:0,chunks:0,storage:'chunks'};
 await transaction('metadata','readwrite',store=>store.add(metadata));let disk;
 if(preferDisk&&(diskFactory||(typeof Worker!=='undefined'&&globalThis.navigator?.storage?.getDirectory))){
  try{
   disk=diskFactory?diskFactory():new WorkerDisk();await disk.open(item.id);metadata.storage='opfs';await putMetadata(metadata);
  }catch(error){
   disk?.abort();disk=null;
   // An unsupported worker can fall back to IndexedDB; disk/quota errors must remain visible.
   if(!['NotSupportedError','TypeError','SecurityError'].includes(error.name)){await putMetadata({...metadata,state:'failed'});throw error;}
   try{await (await directory()).removeEntry(item.id+'.webm');}catch{}
  }
 }
 active.add(item.id);let closed=false;
 return {
  async append(blob){
   if(closed)throw new Error('Recording store is closed');
   if(!blob.size)return;
   if(disk){await disk.append(blob);metadata.size+=blob.size;metadata.chunks++;await putMetadata(metadata);}
   else{
    const next={...metadata,size:metadata.size+blob.size,chunks:metadata.chunks+1};
    const db=await openDatabase();
    await new Promise((resolve,reject)=>{
     const tx=db.transaction(['chunks','metadata'],'readwrite');
     tx.objectStore('chunks').put({recordingId:item.id,index:metadata.chunks,blob});tx.objectStore('metadata').put(next);
     tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
    });
    Object.assign(metadata,next);
   }
  },
  async finish({failed=false,durationMs=0,discardIfEmpty=false,mediaMode}={}){
   if(closed)return;closed=true;let closeError;
   try{await disk?.close();}catch(error){closeError=error;}
   finally{active.delete(item.id);}
   const next={...metadata,state:failed||closeError?'interrupted':'ready',durationMs,...(mediaMode?{mediaMode}:{})};
   await putMetadata(next);if(closeError)throw closeError;
   if(discardIfEmpty&&metadata.size===0){await removeSegment(item.id);return null;}return next;
  }
 };
}
export function isTelegramMiniApp(scope=globalThis){
 return Boolean(scope.Telegram?.WebApp?.initData);
}
export async function downloadRecording(metadata,{onSendToTelegram,scope=globalThis}={}){
 if(metadata.active)throw new Error('Avval yozuvni to‘xtatib saqlang.');
 if(isTelegramMiniApp(scope)){
  const item=await getSegment(metadata.id);if(!item)throw new Error('Yozuv topilmadi.');
  const filename=recordingFileName(item);
  if(typeof scope.navigator?.share==='function'&&typeof scope.File==='function'){
   const file=new scope.File([item.blob],filename,{type:item.mime||'video/webm'});
   if(!scope.navigator.canShare||scope.navigator.canShare({files:[file]})){
    try{
     await scope.navigator.share({files:[file],title:filename});
     return {method:'share'};
    }catch(error){
     if(error?.name==='AbortError')throw error;
    }
   }
  }
  if(typeof onSendToTelegram==='function'){
   const result=await onSendToTelegram(item);
   return {method:'telegram',...(result||{})};
  }
 }
 if(metadata.storage==='chunks'&&typeof scope.showSaveFilePicker==='function'){
  // Invoke the picker before the first await so the user's click remains valid.
  const handle=await scope.showSaveFilePicker({suggestedName:recordingFileName(metadata),types:[{description:'Dars videosi',accept:{'video/webm':['.webm']}}]});
  const writable=await handle.createWritable();
  try{for await(const blob of recordingChunks(metadata))await writable.write(blob);await writable.close();}
  catch(error){await writable.abort().catch(()=>{});throw error;}
  return {method:'download'};
 }
 const item=await getSegment(metadata.id);if(!item)throw new Error('Yozuv topilmadi.');
 const url=URL.createObjectURL(item.blob),link=document.createElement('a');
 link.href=url;link.download=recordingFileName(item);link.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
 return {method:'download'};
}
