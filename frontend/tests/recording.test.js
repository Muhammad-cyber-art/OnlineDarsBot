import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {RoomEvent,Track} from 'livekit-client';
import {LocalRecorder,recordingSupport,mediaError} from '../src/recording.js';
import {createRoomCompositor} from '../src/recordingCompositor.js';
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
  async finish({failed,durationMs,discardIfEmpty,mediaMode}){
   finishCalls++;if(failFinish)throw new Error('disk close failed');
   if(discardIfEmpty&&!chunks.length)return;
   saved.push({...metadata,state:failed?'interrupted':'ready',durationMs,...(mediaMode?{mediaMode}:{}),blob:new Blob(chunks,{type:metadata.mime})});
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

test('audio-only room recording works without getDisplayMedia and includes remote screen audio when local has none',async()=>{
 const f=fixture();
 const audioEnv={
  ...f.env,
  navigator:{},
  MediaRecorder:class extends f.Recorder{static isTypeSupported(type){return type==='audio/webm;codecs=opus';}},
 };
 assert.equal(recordingSupport(audioEnv),'');
 f.room.localParticipant.audioTrackPublications.delete('system');
 const capture=new LocalRecorder(f.room,'room-id',()=>{},err=>f.errors.push(err),{env:audioEnv,storeFactory:f.storeFactory});
 await capture.start();
 const recordedIds=()=>f.Context.instance.sources.map(s=>s.stream.getAudioTracks()[0].id);
 assert.deepEqual(recordedIds(),['mic','remote','other-screen']);
 assert.equal(f.Recorder.instances[0].stream.getTracks().length,1);
 assert.equal(f.Recorder.instances[0].stream.getTracks()[0],f.output);
 f.Recorder.instances[0].emit(new Blob(['audio-data']));
 await capture.stop();
 assert.equal(f.saved.length,1);
 assert.equal(f.saved[0].blob.type,'audio/webm;codecs=opus');
 assert.equal(f.errors.length,0);
});

test('room recording composites screen, camera and audio together and stops only manually',async()=>{
 const f=fixture();
 const videoTrack={id:'comp-video',kind:'video',readyState:'live',stop(){this.stopped=true;}};
 let syncs=0,stopped=0;
 const capture=new LocalRecorder(f.room,'room-id',()=>{},err=>f.errors.push(err),{
  env:f.env,
  storeFactory:f.storeFactory,
  compositorFactory:()=>({track:videoTrack,sync(){syncs++;},stop(){stopped++;}}),
 });
 await capture.start();
 assert.equal(f.Recorder.instances[0].stream.getTracks()[0],videoTrack);
 assert.equal(f.Recorder.instances[0].stream.getTracks()[1],f.output);
 const beforeSync=syncs;
 f.room.emit(RoomEvent.LocalTrackPublished,{track:{source:Track.Source.Camera,mediaStreamTrack:{id:'cam1',kind:'video',readyState:'live'}}});
 f.room.emit(RoomEvent.TrackMuted,{});
 f.room.emit(RoomEvent.TrackUnmuted,{});
 assert.equal(syncs,beforeSync+3);
 f.screen.readyState='ended';f.screen.dispatchEvent(new Event('ended'));
 assert.equal(capture.running,true);
 f.Recorder.instances[0].emit(new Blob(['all-3-streams']));
 await capture.stop();
 assert.equal(stopped,1);
 assert.equal(f.saved.length,1);
 assert.equal(await f.saved[0].blob.text(),'all-3-streamstail');
});

test('compositor tracks active screens, cameras and audio-only state cleanly',()=>{
 const f=fixture();
 const camTrack={id:'cam-1',kind:'video',readyState:'live'};
 const scrTrack={id:'scr-1',kind:'video',readyState:'live'};
 f.room.localParticipant.name='Teacher';
 f.room.localParticipant.isLocal=true;
 f.room.localParticipant.videoTrackPublications=new Map([
  ['cam',{source:Track.Source.Camera,isMuted:false,track:{source:Track.Source.Camera,mediaStreamTrack:camTrack}}],
  ['scr',{source:Track.Source.ScreenShare,isMuted:false,track:{source:Track.Source.ScreenShare,mediaStreamTrack:scrTrack}}],
 ]);
 const ctxOps=[];
 const compTrack={id:'canvas-track',kind:'video',stop(){this.stopped=true;}};
 const createdVideos=[];
 const makeEl=tag=>{
  if(tag==='canvas')return {
   width:0,height:0,
   getContext:()=>({fillStyle:'',strokeStyle:'',lineWidth:0,font:'',textAlign:'',fillRect(){ctxOps.push('fillRect');},strokeRect(){},fillText(){ctxOps.push('fillText');},drawImage(){},measureText:()=>({width:40}),save(){},restore(){}}),
   captureStream:()=>new f.env.MediaStream([compTrack]),
  };
  const el={tag,style:{},muted:false,playsInline:false,autoplay:false,srcObject:null,children:[],setAttribute(){},appendChild(c){this.children.push(c);},remove(){this.removed=true;},play:async()=>{}};
  if(tag==='video')createdVideos.push(el);
  return el;
 };
 const intervals=[];
 const mockEnv={
  ...f.env,
  document:{createElement:makeEl,body:{appendChild(){}}},
  setInterval:(fn,ms)=>{const id={fn,ms};intervals.push(id);return id;},
  clearInterval:id=>{id.cleared=true;},
 };
 const compositor=createRoomCompositor(f.room,mockEnv);
 assert.deepEqual(compositor.counts,{screens:1,cameras:1});
 assert.equal(createdVideos.length,2);
 f.room.localParticipant.videoTrackPublications.clear();
 compositor.sync();
 assert.deepEqual(compositor.counts,{screens:0,cameras:0});
 assert.equal(createdVideos.every(v=>v.removed&&v.srcObject===null),true);
 ctxOps.length=0;
 intervals[0].fn();
 assert.ok(ctxOps.includes('fillText'));
 compositor.stop();
 assert.equal(intervals[0].cleared,true);
 assert.equal(compTrack.stopped,true);
});

test('mediaMode tracks audio-only, video-only, and audio-upgraded-to-both recordings',async()=>{
 // 1. Audio-only room recording -> mediaMode: 'audio'
 const f1=fixture();
 const c1=new LocalRecorder(f1.room,'r1',()=>{},err=>f1.errors.push(err),{env:f1.env,storeFactory:f1.storeFactory});
 await c1.start();
 f1.Recorder.instances[0].emit(new Blob(['audio-only']));
 await c1.stop();
 assert.equal(f1.saved[0].mediaMode,'audio');

 // 2. Started with active camera -> mediaMode: 'video'
 const f2=fixture();
 f2.room.localParticipant.videoTrackPublications=new Map([
  ['cam',{source:Track.Source.Camera,isMuted:false,track:{source:Track.Source.Camera,mediaStreamTrack:{id:'c1',kind:'video',readyState:'live'}}}],
 ]);
 const c2=new LocalRecorder(f2.room,'r2',()=>{},err=>f2.errors.push(err),{env:f2.env,storeFactory:f2.storeFactory});
 await c2.start();
 f2.Recorder.instances[0].emit(new Blob(['video-start']));
 await c2.stop();
 assert.equal(f2.saved[0].mediaMode,'video');

 // 3. Started audio-only, then screen/camera enabled mid-lesson -> mediaMode: 'both'
 const f3=fixture();
 f3.room.localParticipant.videoTrackPublications=new Map();
 const c3=new LocalRecorder(f3.room,'r3',()=>{},err=>f3.errors.push(err),{env:f3.env,storeFactory:f3.storeFactory});
 await c3.start();
 f3.room.localParticipant.videoTrackPublications.set('scr',{
  source:Track.Source.ScreenShare,isMuted:false,
  track:{source:Track.Source.ScreenShare,mediaStreamTrack:{id:'s1',kind:'video',readyState:'live'}},
 });
 f3.room.emit(RoomEvent.LocalTrackPublished,{});
 f3.Recorder.instances[0].emit(new Blob(['mixed']));
 await c3.stop();
 assert.equal(f3.saved[0].mediaMode,'both');
 assert.deepEqual(f1.errors,[]);
 assert.deepEqual(f2.errors,[]);
 assert.deepEqual(f3.errors,[]);
});

test('part rotation works when screenTrack is null (room recording mode)',async()=>{
 const f=fixture();
 const compTrack={id:'comp-rot',kind:'video',readyState:'live',stop(){}};
 const capture=new LocalRecorder(f.room,'r-rot',()=>{},err=>f.errors.push(err),{
  env:f.env,storeFactory:f.storeFactory,maxPartBytes:5,
  compositorFactory:()=>({track:compTrack,sync(){},stop(){}}),
 });
 await capture.start();
 f.Recorder.instances[0].emit(new Blob(['123456']));
 await capture.rotation;
 f.Recorder.instances[1].emit(new Blob(['789']));
 await capture.stop();
 assert.deepEqual(f.errors,[]);
 assert.equal(f.saved.length,2);
 assert.equal(f.saved[0].part,1);
 assert.equal(f.saved[1].part,2);
});

test('pause and resume keep one recording session and exclude paused time from durationMs',async()=>{
 const f=fixture();
 let pausedCalls=0,resumedCalls=0;
 const origStart=f.Recorder.prototype.start;
 f.Recorder.prototype.pause=function(){assert.equal(this.state,'recording');this.state='paused';pausedCalls++;};
 f.Recorder.prototype.resume=function(){assert.equal(this.state,'paused');this.state='recording';resumedCalls++;};
 try{
  await f.capture.start(f.screen);
  f.Recorder.instances[0].emit(new Blob(['part-a']));
  assert.equal(f.capture.pause(),true);
  assert.equal(f.capture.paused,true);
  assert.equal(f.capture.pause(),false);
  assert.equal(pausedCalls,1);
  assert.equal(f.events.at(-1).paused,true);
  await new Promise(resolve=>setTimeout(resolve,80));
  assert.equal(f.capture.resume(),true);
  assert.equal(f.capture.paused,false);
  assert.equal(f.capture.resume(),false);
  assert.equal(resumedCalls,1);
  assert.equal(f.events.at(-1).paused,false);
  f.Recorder.instances[0].emit(new Blob(['part-b']));
  await f.capture.stop();
  assert.equal(f.saved.length,1);
  assert.equal(await f.saved[0].blob.text(),'part-apart-btail');
  assert.ok(f.saved[0].durationMs<60);
  assert.deepEqual(f.errors,[]);
 }finally{
  f.Recorder.prototype.start=origStart;
  delete f.Recorder.prototype.pause;
  delete f.Recorder.prototype.resume;
 }
});

test('stopping while paused finalizes the recording cleanly',async()=>{
 const f=fixture();
 f.Recorder.prototype.pause=function(){this.state='paused';};
 f.Recorder.prototype.resume=function(){this.state='recording';};
 try{
  await f.capture.start(f.screen);
  f.Recorder.instances[0].emit(new Blob(['before-pause']));
  assert.equal(f.capture.pause(),true);
  await new Promise(resolve=>setTimeout(resolve,40));
  await f.capture.stop();
  assert.equal(f.capture.paused,false);
  assert.equal(f.saved.length,1);
  assert.equal(await f.saved[0].blob.text(),'before-pausetail');
  assert.deepEqual(f.errors,[]);
 }finally{
  delete f.Recorder.prototype.pause;
  delete f.Recorder.prototype.resume;
 }
});
