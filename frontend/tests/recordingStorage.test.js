import test from 'node:test';
import assert from 'node:assert/strict';
import {IDBFactory} from 'fake-indexeddb';
globalThis.indexedDB=new IDBFactory();
const storage=await import('../src/recording.js?storage-migration');
const {createRecordingStore}=await import('../src/recordingStorage.js');
const finished=tx=>new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);});
test('legacy recordings migrate without losing bytes; UI lists contain metadata only',async()=>{
 const request=indexedDB.open('lesson-recordings',1);
 request.onupgradeneeded=()=>request.result.createObjectStore('segments',{keyPath:'id'});
 const db=await new Promise((resolve,reject)=>{request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);});
 const tx=db.transaction('segments','readwrite');
 tx.objectStore('segments').put({id:'kept',roomId:'room-a',created:123,blob:new Blob(['old video'])});
 tx.objectStore('segments').put({id:'other',roomId:'room-b',created:124,blob:new Blob(['different video'])});
 await finished(tx);db.close();
 const list=await storage.segmentMetadata('room-a');
 assert.equal(list.length,1);assert.equal(list[0].size,9);assert.equal('blob' in list[0],false);
 assert.equal(await (await storage.getSegment('kept')).blob.text(),'old video');
 assert.equal((await storage.segmentMetadata()).length,2);
 await storage.removeSegment('kept');
 assert.equal(await storage.getSegment('kept'),undefined);assert.deepEqual(await storage.segmentMetadata('room-a'),[]);
 assert.equal(await (await storage.getSegment('other')).blob.text(),'different video');
});
test('metadata projection never retains the video Blob object',()=>{
 const blob=new Blob(['recorded']);
 const value=storage.recordingMetadata({id:'x',roomId:'room',created:1,blob});
 assert.equal(value.size,blob.size);assert.equal('blob' in value,false);
});

test('new recording writes metadata and video atomically and remains downloadable',async()=>{
 const {EventEmitter}=await import('node:events');
 const room=new EventEmitter();room.localParticipant={audioTrackPublications:new Map()};room.remoteParticipants=new Map();
 class Stream{constructor(tracks){this.tracks=tracks;}getTracks(){return this.tracks;}getAudioTracks(){return this.tracks.filter(track=>track.kind==='audio');}}
 class Context{constructor(){this.state='running';}async resume(){}createMediaStreamDestination(){return {stream:new Stream([{kind:'audio',stop(){}}])};}async close(){this.state='closed';}}
 class Recorder{static isTypeSupported(){return true;}constructor(){this.state='inactive';}start(){this.state='recording';}stop(){this.state='inactive';queueMicrotask(()=>{this.ondataavailable({data:new Blob(['new video'])});this.onstop();});}}
 const screen=new EventTarget();screen.readyState='live';screen.kind='video';
 const capture=new storage.LocalRecorder(room,'new-room',()=>{},error=>{throw error;},{env:{isSecureContext:true,navigator:{mediaDevices:{getDisplayMedia(){}}},MediaRecorder:Recorder,AudioContext:Context,MediaStream:Stream}});
 await capture.start(screen);await capture.stop();
 const rows=await storage.segmentMetadata('new-room');assert.equal(rows.length,1);assert.equal(rows[0].size,9);assert.equal('blob' in rows[0],false);
 assert.equal(await (await storage.getSegment(rows[0].id)).blob.text(),'new video');
 await storage.removeSegment(rows[0].id);assert.deepEqual(await storage.segmentMetadata('new-room'),[]);
});


test('fallback chunks stay ordered under one manifest and deletion removes their bytes',async()=>{
 const sink=await createRecordingStore({id:'whole-file',roomId:'one-room',created:1,mime:'video/webm'},{preferDisk:false});
 await sink.append(new Blob(['header']));await sink.append(new Blob(['middle']));await sink.append(new Blob(['tail']));
 const list=await storage.segmentMetadata('one-room');
 assert.equal(list.length,1);assert.equal(list[0].active,true);assert.equal(list[0].size,16);
 await assert.rejects(storage.getSegment('whole-file'),/Avval/);await assert.rejects(storage.removeSegment('whole-file'),/o‘chirib/);
 await sink.finish({durationMs:180000});await sink.finish();
 const ready=await storage.segmentMetadata('one-room');assert.equal(ready[0].state,'ready');assert.equal(ready[0].durationMs,180000);
 assert.equal(await (await storage.getSegment('whole-file')).blob.text(),'headermiddletail');
 await storage.removeSegment('whole-file');assert.deepEqual(await storage.segmentMetadata('one-room'),[]);
 const req=indexedDB.open('lesson-recordings',3);
 const db=await new Promise(resolve=>{req.onsuccess=()=>resolve(req.result);});
 const tx=db.transaction('chunks','readonly'),count=tx.objectStore('chunks').index('recordingId').count('whole-file');
 await finished(tx);assert.equal(count.result,0);db.close();
});
test('OPFS manifest retains one file, and interrupted prefix remains downloadable',async()=>{
 const original=Object.getOwnPropertyDescriptor(navigator,'storage'),files=new Map();
 const folder={
  async getFileHandle(name){return {getFile:async()=>new Blob(files.get(name)||[])};},
  async removeEntry(name){files.delete(name);}
 };
 Object.defineProperty(navigator,'storage',{value:{getDirectory:async()=>({getDirectoryHandle:async()=>folder})},configurable:true});
 let fileName,closed=0;
 const disk={async open(id){fileName=id+'.webm';files.set(fileName,[]);},async append(blob){files.get(fileName).push(blob);},async close(){closed++;},abort(){}};
 try{
  const sink=await createRecordingStore({id:'disk-file',roomId:'disk-room',created:2,mime:'video/webm'},{diskFactory:()=>disk});
  await sink.append(new Blob(['one']));await sink.append(new Blob(['file']));
  await sink.finish({failed:true,durationMs:10000});
  const rows=await storage.segmentMetadata('disk-room');assert.equal(rows.length,1);assert.equal(rows[0].storage,'opfs');assert.equal(rows[0].state,'interrupted');
  assert.equal(await (await storage.getSegment('disk-file')).blob.text(),'onefile');assert.equal(closed,1);
  await storage.removeSegment('disk-file');assert.equal(files.size,0);
 }finally{if(original)Object.defineProperty(navigator,'storage',original);else delete navigator.storage;}
});
test('unsupported disk worker falls back to persisted chunks; quota errors stay visible',async()=>{
 let aborted=false;
 const sink=await createRecordingStore({id:'fallback-file',roomId:'fallback-room',created:3,mime:'video/webm'},
  {diskFactory:()=>({async open(){throw new DOMException('unsupported','NotSupportedError');},abort(){aborted=true;}})});
 await sink.append(new Blob(['still-one-file']));await sink.finish();
 assert.equal(aborted,true);assert.equal((await storage.segmentMetadata('fallback-room'))[0].storage,'chunks');
 assert.equal(await (await storage.getSegment('fallback-file')).blob.text(),'still-one-file');await storage.removeSegment('fallback-file');
 await assert.rejects(createRecordingStore({id:'quota-file',roomId:'quota-room',created:4},
  {diskFactory:()=>({async open(){throw new DOMException('disk full','QuotaExceededError');},abort(){}})}),/disk full/);
 assert.equal((await storage.segmentMetadata('quota-room'))[0].state,'failed');await storage.removeSegment('quota-file');
});


test('a duplicate recording ID cannot overwrite an existing local file',async()=>{
 const sink=await createRecordingStore({id:'unique-recording',roomId:'unique-room',created:5,mime:'video/webm'},{preferDisk:false});
 await sink.append(new Blob(['original']));
 await assert.rejects(createRecordingStore({id:'unique-recording',roomId:'other-room',created:6},{preferDisk:false}));
 await sink.finish();
 assert.equal(await (await storage.getSegment('unique-recording')).blob.text(),'original');
 assert.equal((await storage.segmentMetadata('unique-room')).length,1);await storage.removeSegment('unique-recording');
});

test('current v2 metadata migrates to v3 without losing the saved video',async()=>{
 const originalDB=globalThis.indexedDB;globalThis.indexedDB=new IDBFactory();
 try{
  const req=indexedDB.open('lesson-recordings',2);
  req.onupgradeneeded=()=>{req.result.createObjectStore('segments',{keyPath:'id'});req.result.createObjectStore('metadata',{keyPath:'id'}).createIndex('roomId','roomId');};
  const db=await new Promise(resolve=>{req.onsuccess=()=>resolve(req.result);});
  const tx=db.transaction(['segments','metadata'],'readwrite');
  tx.objectStore('segments').put({id:'v2-kept',roomId:'v2-room',created:10,blob:new Blob(['v2-video'])});
  tx.objectStore('metadata').put({id:'v2-kept',roomId:'v2-room',created:10,size:8});
  await finished(tx);db.close();
  const migrated=await import('../src/recordingStorage.js?v2-migration');
  assert.equal((await migrated.segmentMetadata('v2-room'))[0].state,'ready');
  assert.equal(await (await migrated.getSegment('v2-kept')).blob.text(),'v2-video');
  await migrated.removeSegment('v2-kept');
 }finally{globalThis.indexedDB=originalDB;}
});
test('fallback export opens one picker and streams ordered data into one output file',async()=>{
 const {downloadRecording}=await import('../src/recordingStorage.js');
 const sink=await createRecordingStore({id:'export-one',roomId:'export-room',created:11,mime:'video/webm'},{preferDisk:false});
 await sink.append(new Blob(['header']));await sink.append(new Blob(['last']));await sink.finish();
 const metadata=(await storage.segmentMetadata('export-room'))[0];
 const originalPicker=globalThis.showSaveFilePicker;let selected=0,closed=0;const writes=[];
 globalThis.showSaveFilePicker=async()=>{selected++;return {createWritable:async()=>({async write(blob){writes.push(await blob.text());},async close(){closed++;},async abort(){}})};};
 try{
  const pending=downloadRecording(metadata);assert.equal(selected,1);await pending;
  assert.deepEqual(writes,['header','last']);assert.equal(closed,1);
 }finally{globalThis.showSaveFilePicker=originalPicker;await storage.removeSegment('export-one');}
});


test('part metadata stays ordered and cancelled empty preparation leaves no file entry',async()=>{
 const empty=await createRecordingStore({id:'empty-prepared',roomId:'parts-room',created:20,sessionCreated:20,sessionId:'test-session',part:3,mime:'video/webm'},{preferDisk:false});
 await empty.finish({discardIfEmpty:true});assert.deepEqual(await storage.segmentMetadata('parts-room'),[]);
 for(const [id,part] of [['a-second',2],['z-first',1]]){
  const sink=await createRecordingStore({id,roomId:'parts-room',created:20,sessionCreated:20,sessionId:'test-session',part,mime:'video/webm'},{preferDisk:false});
  await sink.append(new Blob(['header-'+part]));await sink.finish();
 }
 const rows=await storage.segmentMetadata('parts-room');
 assert.deepEqual(rows.map(row=>row.part),[1,2]);assert.equal(rows[0].sessionId,'test-session');
 assert.equal((await storage.getSegment(rows[1].id)).sessionCreated,20);
 for(const row of rows)await storage.removeSegment(row.id);
});

test('Mini App download shares natively when supported and falls back to Telegram bot chat otherwise',async()=>{
 const store=await createRecordingStore({id:'mini-app-1',roomId:'room-1',created:400,mime:'video/webm'},{preferDisk:false});
 await store.append(new Blob(['hello']));
 await store.finish({durationMs:1000});

 const shared=[];
 const shareScope={
  Telegram:{WebApp:{initData:'signed'}},
  File:class MockFile{constructor(parts,name,opts){this.parts=parts;this.name=name;this.type=opts?.type;}},
  navigator:{canShare:()=>true,share:async data=>{shared.push(data);}},
 };
 let fallbackCalls=0;
 const res1=await storage.downloadRecording({id:'mini-app-1',storage:'chunks'},{scope:shareScope,onSendToTelegram:async()=>{fallbackCalls++;}});
 assert.equal(res1.method,'share');
 assert.equal(shared.length,1);
 assert.equal(fallbackCalls,0);

 // AbortError means the user cancelled the share sheet; do not auto-upload.
 const abortScope={...shareScope,navigator:{canShare:()=>true,share:async()=>{throw Object.assign(new Error('cancelled'),{name:'AbortError'});}}};
 await assert.rejects(storage.downloadRecording({id:'mini-app-1',storage:'chunks'},{scope:abortScope,onSendToTelegram:async()=>{fallbackCalls++;}}),{name:'AbortError'});
 assert.equal(fallbackCalls,0);

 // When Web Share is unavailable (e.g. Telegram Desktop WebView), send via Telegram bot chat.
 const noShareScope={Telegram:{WebApp:{initData:'signed'}},navigator:{}};
 const res2=await storage.downloadRecording({id:'mini-app-1',storage:'chunks'},{scope:noShareScope,onSendToTelegram:async item=>{fallbackCalls++;return {bot_link:'https://t.me/bot',bytes:item.blob.size};}});
 assert.equal(res2.method,'telegram');
 assert.equal(res2.bot_link,'https://t.me/bot');
 assert.equal(fallbackCalls,1);

 await storage.removeSegment('mini-app-1');
});
