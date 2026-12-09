import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {RoomEvent} from 'livekit-client';
import {LocalRecorder,recordingSupport,mediaError} from '../src/recording.js';
function fixture({failWrite=false,failFinish=false,failStart=false,maxPendingBytes,maxPartBytes}={}){
 const audio=id=>({id,kind:'audio',readyState:'live',stop(){this.stopped=true;}});
 const mic=audio('mic'),remote=audio('remote'),system=audio('system'),output=audio('output'),otherSystem=audio('other-screen');
 const screen=new EventTarget();Object.assign(screen,{id:'screen',kind:'video',readyState:'live'});
 class Stream{constructor(tracks){this.tracks=tracks;}getAudioTracks(){return this.tracks.filter(x=>x.kind==='audio');}getTracks(){return this.tracks;}}
 class Context{
  constructor(){this.state='running';this.sources=[];Context.instance=this;}
  async resume(){}
  createMediaStreamDestination(){return {stream:new Stream([output])};}
  createMediaStreamSource(stream){const source={stream,connect(){},disconnect(){this.disconnected=true;}};this.sources.push(source);return source;}
  async close(){this.state='closed';}
 }
 class Recorder{
  static isTypeSupported(type){return type==='video/webm;codecs=vp8,opus';}
  constructor(stream){this.stream=stream;this.state='inactive';Recorder.instances.push(this);}
  start(){if(failStart)throw new Error('encoder unavailable');this.state='recording';}
  emit(blob){this.ondataavailable({data:blob});}
  stop(){assert.notEqual(this.state,'inactive');this.state='inactive';queueMicrotask(()=>{this.emit(new Blob(['tail']));this.onstop();});}
 }
 Recorder.instances=[];
 const room=new EventEmitter();
 room.localParticipant={audioTrackPublications:new Map([['mic',{track:{source:'microphone',mediaStreamTrack:mic}}],['system',{track:{source:'screen_share_audio',mediaStreamTrack:system}}]])};
 room.remoteParticipants=new Map([['student',{audioTrackPublications:new Map([['remote',{track:{source:'microphone',mediaStreamTrack:remote}}],['other-screen',{track:{source:'screen_share_audio',mediaStreamTrack:otherSystem}}]])}]]);
 const saved=[],errors=[],appended=[],events=[];let notified=0,finishCalls=0;
 const env={isSecureContext:true,navigator:{mediaDevices:{getDisplayMedia(){}}},MediaRecorder:Recorder,AudioContext:Context,MediaStream:Stream};
 const storeFactory=async metadata=>{const chunks=[];return ({
  async append(blob){if(failWrite)throw new Error('disk quota');appended.push(blob);chunks.push(blob);},
  async finish({failed,durationMs,discardIfEmpty}){
   finishCalls++;if(failFinish)throw new Error('disk close failed');
   if(discardIfEmpty&&!chunks.length)return;
   saved.push({...metadata,state:failed?'interrupted':'ready',durationMs,blob:new Blob(chunks,{type:metadata.mime})});
  }
 });};
 const capture=new LocalRecorder(room,'room-id',value=>{notified++;events.push(value);},error=>errors.push(error),{env,storeFactory,maxPendingBytes,maxPartBytes});
 return {capture,screen,mic,remote,output,Context,Recorder,room,saved,errors,env,appended,events,storeFactory,get notified(){return notified;},get finishCalls(){return finishCalls;}};
}
test('one recording mixes its own screen audio and microphones; concurrent stop saves once',async()=>{
 const f=fixture();await f.capture.start(f.screen);
 assert.equal(f.Context.instance.sources.length,3);
 assert.equal(f.Recorder.instances[0].stream.getTracks()[0],f.screen);
 f.Recorder.instances[0].emit(new Blob(['header']));f.Recorder.instances[0].emit(new Blob(['body']));
 await Promise.all([f.capture.stop(),f.capture.stop()]);
 assert.equal(f.saved.length,1);assert.equal(await f.saved[0].blob.text(),'headerbodytail');
 assert.equal(f.saved[0].blob.type,'video/webm;codecs=vp8,opus');
 assert.equal(f.finishCalls,1);assert.equal(f.capture.pendingBytes,0);
 assert.equal(f.Context.instance.state,'closed');assert.equal(f.room.eventNames().length,0);
 assert.equal(f.output.stopped,true);assert.equal(f.mic.stopped,undefined);
});
test('over two minutes and over 32 MiB stay in the same encoder session and file',async t=>{
 t.mock.timers.enable({apis:['setTimeout']});
 const f=fixture();await f.capture.start(f.screen);
 t.mock.timers.tick(121000);assert.equal(f.Recorder.instances[0].state,'recording');
 const blob=new Blob([new Uint8Array(1024*1024)]);
 for(let i=0;i<40;i++){f.Recorder.instances[0].emit(blob);await f.capture.writeChain;}
 assert.equal(f.Recorder.instances.length,1);assert.equal(f.saved.length,0);
 await f.capture.stop();
 assert.equal(f.saved.length,1);assert.equal(f.saved[0].blob.size,40*1024*1024+4);
 assert.equal(f.saved[0].state,'ready');assert.equal(f.Recorder.instances.length,1);
});
test('browser Stop sharing drains the final data and detaches listeners',async()=>{
 const f=fixture();await f.capture.start(f.screen);
 f.screen.readyState='ended';f.screen.dispatchEvent(new Event('ended'));
 await f.capture.stop();assert.equal(f.saved.length,1);assert.equal(f.room.eventNames().length,0);
});
test('new audio is mixed once and removed tracks are disconnected',async()=>{
 const f=fixture();await f.capture.start(f.screen);
 const track={mediaStreamTrack:{id:'late',kind:'audio',readyState:'live'}};
 f.room.emit(RoomEvent.TrackSubscribed,track);f.room.emit(RoomEvent.TrackSubscribed,track);
 assert.equal(f.Context.instance.sources.length,4);
 f.room.emit(RoomEvent.TrackUnsubscribed,track);
 assert.equal(f.Context.instance.sources[3].disconnected,true);await f.capture.stop();
});
test('write failure stops only recording, marks interrupted and always resolves stop',async()=>{
 const f=fixture({failWrite:true});await f.capture.start(f.screen);
 f.Recorder.instances[0].emit(new Blob(['header']));await f.capture.writeChain;await f.capture.stop();
 assert.equal(f.errors.length,1);assert.equal(f.saved.length,0);
 assert.equal(f.notified,1);assert.equal(f.Context.instance.state,'closed');assert.equal(f.screen.readyState,'live');
});
test('close failure and fatal encoder failure still clean up and notify once',async()=>{
 for(const options of [{failFinish:true},{}]){
  const f=fixture(options);await f.capture.start(f.screen);
  if(!options.failFinish)f.Recorder.instances[0].onerror({error:{message:'encoder failed'}});
  await f.capture.stop();assert.equal(f.errors.length,1);assert.equal(f.notified,1);assert.equal(f.Context.instance.state,'closed');
 }
});
test('slow disk backpressure stops safely instead of retaining the entire lesson in RAM',async()=>{
 const f=fixture({maxPendingBytes:3});await f.capture.start(f.screen);
 f.Recorder.instances[0].emit(new Blob(['header']));await f.capture.stop();
 assert.equal(f.Recorder.instances.length,1);assert.equal(f.saved.length,1);assert.equal(f.saved[0].state,'interrupted');
 assert.match(f.errors[0].message,/Diskka/);assert.equal(f.capture.pendingBytes,0);
});
test('startup failures release resources without stopping the shared screen',async()=>{
 const f=fixture({failStart:true});await assert.rejects(f.capture.start(f.screen),/encoder/);
 assert.equal(f.room.eventNames().length,0);assert.equal(f.Context.instance.state,'closed');
 await f.capture.stop();assert.equal(f.screen.readyState,'live');
 const denied=new LocalRecorder(f.room,'room',()=>{},()=>{},{env:f.env,storeFactory:async()=>{throw new Error('storage denied');}});
 await assert.rejects(denied.start(f.screen),/storage denied/);await denied.stop();
});
test('capability and permission failures produce useful messages',()=>{
 const f=fixture();assert.equal(recordingSupport(f.env),'');
 assert.match(recordingSupport({...f.env,isSecureContext:false}),/HTTPS/);
 assert.match(recordingSupport({...f.env,MediaRecorder:null}),/Chrome/);
 assert.match(mediaError({name:'NotAllowedError'}),/ruxsat/);
 assert.match(mediaError({message:'could not establish pc connection'}),/media/);
});


test('a second presenter video audio is excluded from the local recording, including late subscriptions',async()=>{
 const f=fixture();await f.capture.start(f.screen);
 const recorded=()=>f.Context.instance.sources.map(source=>source.stream.getAudioTracks()[0].id);
 assert.deepEqual(recorded(),['mic','system','remote']);
 f.room.emit(RoomEvent.TrackSubscribed,{source:'screen_share_audio',mediaStreamTrack:{id:'late-other-video',kind:'audio',readyState:'live'}});
 assert.deepEqual(recorded(),['mic','system','remote']);
 await f.capture.stop();
 assert.equal(f.saved.length,1);
 assert.match(mediaError({message:'failed to publish track, insufficient permissions'}),/ruxsat/);
});


test('size rotation starts the next encoder on the same stream before old file finalization',async()=>{
 const f=fixture({maxPartBytes:10});await f.capture.start(f.screen);
 f.Recorder.instances[0].emit(new Blob(['first-head']));
 await f.capture.rotation;await f.capture.parts[0].done;
 assert.equal(f.Recorder.instances.length,2);
 assert.equal(f.Recorder.instances[0].stream,f.Recorder.instances[1].stream);
 assert.equal(f.capture.running,true);assert.equal(f.Context.instance.state,'running');assert.equal(f.output.stopped,undefined);
 f.Recorder.instances[1].emit(new Blob(['next']));
 await f.capture.stop();
 assert.deepEqual(f.saved.map(row=>row.part),[1,2]);
 assert.equal(await f.saved[0].blob.text(),'first-headtail');
 assert.equal(await f.saved[1].blob.text(),'nexttail');
 assert.equal(f.saved[0].sessionId,f.saved[1].sessionId);assert.notEqual(f.saved[0].id,f.saved[1].id);
 assert.equal(f.events[0].final,false);assert.equal(f.events.at(-1).final,true);assert.equal(f.notified,2);
});
test('stop while next file is being prepared cannot restart recording or save an empty part',async()=>{
 const f=fixture();let release;const gate=new Promise(resolve=>{release=resolve;});
 const capture=new LocalRecorder(f.room,'room',()=>{},error=>f.errors.push(error),{env:f.env,maxPartBytes:10,
  storeFactory:async metadata=>{if(metadata.part===2)await gate;return f.storeFactory(metadata);}});
 await capture.start(f.screen);f.Recorder.instances[0].emit(new Blob(['first-head']));
 const stopped=capture.stop();release();await stopped;
 assert.equal(f.Recorder.instances.length,1);assert.equal(f.saved.length,1);assert.equal(f.screen.readyState,'live');
 assert.equal(f.errors.length,0);
});
test('stop waits for both file closures during a handoff',async()=>{
 const f=fixture();let release;const gate=new Promise(resolve=>{release=resolve;});
 const capture=new LocalRecorder(f.room,'room',()=>{},error=>f.errors.push(error),{env:f.env,maxPartBytes:10,
  storeFactory:async metadata=>{const sink=await f.storeFactory(metadata);return {...sink,async finish(options){if(metadata.part===1)await gate;return sink.finish(options);}};}});
 await capture.start(f.screen);f.Recorder.instances[0].emit(new Blob(['first-head']));await capture.rotation;
 assert.equal(f.Recorder.instances.length,2);assert.equal(capture.running,true);
 let stopped=false;const done=capture.stop().then(()=>{stopped=true;});
 await new Promise(resolve=>setImmediate(resolve));assert.equal(stopped,false);
 release();await done;assert.equal(f.saved.length,2);assert.equal(f.Context.instance.state,'closed');
});
test('next-file storage failure preserves the existing prefix and stops without retries',async()=>{
 const f=fixture();let attempts=0;
 const capture=new LocalRecorder(f.room,'room',()=>{},error=>f.errors.push(error),{env:f.env,maxPartBytes:10,
  storeFactory:async metadata=>{attempts++;if(metadata.part===2)throw new Error('disk quota');return f.storeFactory(metadata);}});
 await capture.start(f.screen);f.Recorder.instances[0].emit(new Blob(['first-head']));
 await capture.rotation;await capture.stop();
 assert.equal(attempts,2);assert.equal(f.Recorder.instances.length,1);assert.equal(f.saved.length,1);
 assert.equal(f.saved[0].state,'interrupted');assert.equal(f.errors.length,1);assert.equal(f.screen.readyState,'live');
});
test('repeated rotation numbers parts monotonically within one lesson session',async()=>{
 const f=fixture({maxPartBytes:10});await f.capture.start(f.screen);
 for(let index=0;index<3;index++){f.Recorder.instances[index].emit(new Blob(['nextheader']));await f.capture.rotation;}
 await f.capture.stop();
 assert.deepEqual(f.saved.map(row=>row.part).sort((a,b)=>a-b),[1,2,3,4]);
 assert.equal(new Set(f.saved.map(row=>row.sessionId)).size,1);assert.equal(f.errors.length,0);
 assert.equal(f.Recorder.instances.length,4);
});
