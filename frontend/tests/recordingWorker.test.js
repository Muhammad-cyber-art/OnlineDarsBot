import test from 'node:test';
import assert from 'node:assert/strict';
import {Worker as NodeWorker} from 'node:worker_threads';
import {mkdtemp,readFile,readdir,unlink,rmdir,mkdir} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {IDBFactory} from 'fake-indexeddb';

test('real worker message pipeline appends ordered bytes to one disk file and closes it',async()=>{
 const root=await mkdtemp(join(tmpdir(),'lesson-recording-')),directory=join(root,'lesson-recordings');
 const originalWorker=globalThis.Worker,originalDB=globalThis.indexedDB;
 const originalStorage=Object.getOwnPropertyDescriptor(navigator,'storage');
 globalThis.indexedDB=new IDBFactory();
 Object.defineProperty(navigator,'storage',{value:{getDirectory:async()=>({getDirectoryHandle:async()=>{
  await mkdir(directory,{recursive:true});
  return {getFileHandle:async name=>({getFile:async()=>new Blob([await readFile(join(directory,name))])}),removeEntry:async name=>unlink(join(directory,name))};
 }})},configurable:true});
 const program=`
 const {parentPort,workerData}=require('node:worker_threads');
 const fs=require('node:fs'),path=require('node:path');
 global.self={postMessage:value=>parentPort.postMessage(value)};
 Object.defineProperty(global,'navigator',{value:{storage:{getDirectory:async()=>({getDirectoryHandle:async()=>{
  const directory=path.join(workerData.root,'lesson-recordings');fs.mkdirSync(directory,{recursive:true});
  return {getFileHandle:async name=>({createSyncAccessHandle:async()=>{
   const file=path.join(directory,name),fd=fs.openSync(file,'a+');
   return {getSize:()=>fs.fstatSync(fd).size,write:(bytes,{at})=>fs.writeSync(fd,bytes,0,bytes.length,at),flush:()=>fs.fsyncSync(fd),close:()=>fs.closeSync(fd)};
  }})};
 }})}}});
 import(workerData.module).then(()=>parentPort.on('message',data=>self.onmessage({data})));
 `;
 let workers=[];
 globalThis.Worker=class {
  constructor(url){
   this.worker=new NodeWorker(program,{eval:true,workerData:{root,module:url.href}});workers.push(this.worker);
   this.worker.on('message',data=>this.onmessage?.({data}));this.worker.on('error',error=>this.onerror?.(error));
  }
  postMessage(message,transfer){this.worker.postMessage(message,transfer);}
  terminate(){return this.worker.terminate();}
 };
 let sink;
 try{
  const store=await import('../src/recordingStorage.js?worker-integration');
  sink=await store.createRecordingStore({id:'one-durable-file',roomId:'test-room',created:1,mime:'video/webm'});
  for(const value of ['header','video-and-audio','last-data'])await sink.append(new Blob([value]));
  await sink.finish({durationMs:180001});
  assert.deepEqual(await readdir(directory),['one-durable-file.webm']);
  assert.equal((await store.segmentMetadata('test-room'))[0].storage,'opfs');
  assert.equal(await (await store.getSegment('one-durable-file')).blob.text(),'headervideo-and-audiolast-data');
  await store.removeSegment('one-durable-file');assert.deepEqual(await readdir(directory),[]);
 }finally{
  await sink?.finish().catch(()=>{});await Promise.all(workers.map(worker=>worker.terminate()));
  globalThis.Worker=originalWorker;globalThis.indexedDB=originalDB;
  if(originalStorage)Object.defineProperty(navigator,'storage',originalStorage);else delete navigator.storage;
  for(const name of await readdir(directory).catch(()=>[]))await unlink(join(directory,name));
  await rmdir(directory).catch(()=>{});await rmdir(root);
 }
});
