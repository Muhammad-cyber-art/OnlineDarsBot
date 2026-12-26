import {RoomEvent,Track} from 'livekit-client';
import {RECORDING_PART_BYTES} from './recordingParts.js';
import {recordAudioAllowed} from './mediaPolicy.js';
import {createRoomCompositor} from './recordingCompositor.js';
import {createRecordingStore} from './recordingStorage.js';
export {recordingMetadata,segments,segmentMetadata,getSegment,removeSegment,downloadRecording} from './recordingStorage.js';

export function recordingSupport(scope=globalThis){
 if(!scope.isSecureContext)return 'Yozuv uchun HTTPS yoki localhost kerak.';
 if(!scope.MediaRecorder||!scope.AudioContext)return 'Bu brauzer lokal yozuvni qo‘llamaydi. Chrome yoki Edge’dan foydalaning.';
 if(!['video/webm;codecs=vp8,opus','video/webm','audio/webm;codecs=opus','audio/webm'].some(type=>scope.MediaRecorder.isTypeSupported(type)))return 'Brauzer WebM yozuv formatini qo‘llamaydi.';
 return '';
}
export function mediaError(error){
 if(/insufficient permissions/i.test(error?.message||''))return 'Ushbu media manbasi uchun ruxsat yo‘q yoki yaqinda o‘zgargan. Xona ruxsatlarini yangilang.';
 if(/could not establish pc connection/i.test(error?.message||''))return 'Jonli darsning media ulanishi o‘rnatilmadi. Qayta ulaning. Takrorlansa, serverning media tarmoq sozlamalarini tekshirish kerak.';
 if(error?.name==='NotAllowedError')return 'Kamera, ekran yoki mikrofon ruxsati berilmadi. Tugmani qayta bosib, brauzerda ruxsat bering.';
 if(error?.name==='NotFoundError')return 'Kamera, mikrofon yoki ulashish mumkin bo‘lgan ekran topilmadi.';
 if(error?.name==='NotReadableError')return 'Kamera, ekran yoki mikrofonni ochib bo‘lmadi. Qurilma bandligini va tizim ruxsatlarini tekshiring.';
 return error?.message||'Media amalini bajarib bo‘lmadi.';
}
function hasActiveRoomVideo(room,screenTrack=null){
 if(screenTrack&&screenTrack.readyState==='live')return true;
 const participants=[room?.localParticipant,...(room?.remoteParticipants?.values()||[])].filter(Boolean);
 for(const participant of participants){
  const publications=participant.videoTrackPublications?.values()||participant.trackPublications?.values()||[];
  for(const publication of publications){
   const track=publication.track;
   if(!track||publication.isMuted)continue;
   const media=track.mediaStreamTrack;
   if(!media||media.kind!=='video'||media.readyState!=='live')continue;
   const source=publication.source??track.source;
   if(source===Track.Source.ScreenShare||source===Track.Source.Camera)return true;
  }
 }
 return false;
}
/** One lesson session; independently playable files rotate only at the large-file threshold. */
export class LocalRecorder{
 constructor(room,roomId,notify=()=>{},onError=()=>{},dependencies={}){
  this.room=room;this.roomId=roomId;this.notify=notify;this.onError=onError;this.inputs=new Map();
  this.env=dependencies.env||globalThis;this.storeFactory=dependencies.storeFactory||createRecordingStore;
  this.compositorFactory=dependencies.compositorFactory;
  this.maxPendingBytes=dependencies.maxPendingBytes??32*1024*1024;
  this.maxPartBytes=dependencies.maxPartBytes??RECORDING_PART_BYTES;
  if(!Number.isSafeInteger(this.maxPartBytes)||this.maxPartBytes<=0)throw new Error('Invalid recording part limit');
  this.pendingBytes=0;this.writeChain=Promise.resolve();this.parts=[];this.extraAudio=new Map();
  this.startedWithVideo=false;this.hadVideo=false;this.paused=false;
 }
 noteVideoPresence(){
  if(hasActiveRoomVideo(this.room,this.screen))this.hadVideo=true;
 }
 resolveMediaMode(){
  if(!this.hadVideo)return 'audio';
  return this.startedWithVideo?'video':'both';
 }
 hasLocalScreenAudio(){
  const publications=this.room.localParticipant?.audioTrackPublications?.values()||[];
  for(const publication of publications){
   const track=publication.track;
   if(track&&!publication.isMuted&&(publication.source??track.source)===Track.Source.ScreenShareAudio&&track.mediaStreamTrack?.readyState==='live'){
    return true;
   }
  }
  return false;
 }
 syncAudio(){
  if(!this.context||!this.destination)return;
  const localScreen=this.hasLocalScreenAudio();
  const desired=new Map();
  const participants=[this.room.localParticipant,...(this.room.remoteParticipants?.values()||[])].filter(Boolean);
  for(const participant of participants){
   const isLocal=participant===this.room.localParticipant;
   for(const publication of participant.audioTrackPublications?.values()||[]){
    const track=publication.track,media=track?.mediaStreamTrack;
    if(!media||media.kind!=='audio'||media.readyState!=='live'||publication.isMuted)continue;
    if(!recordAudioAllowed(track,isLocal,localScreen))continue;
    desired.set(media.id,media);
   }
  }
  for(const [id,entry] of this.extraAudio){
   const media=entry.track?.mediaStreamTrack;
   if(!media||media.kind!=='audio'||media.readyState!=='live'||entry.publication?.isMuted){if(media?.readyState!=='live')this.extraAudio.delete(id);continue;}
   if(recordAudioAllowed(entry.track,false,localScreen))desired.set(id,media);
  }
  for(const [id,source] of this.inputs){
   if(!desired.has(id)){source.disconnect();this.inputs.delete(id);}
  }
  for(const [id,media] of desired){
   if(this.inputs.has(id))continue;
   try{
    const source=this.context.createMediaStreamSource(new this.env.MediaStream([media]));
    source.connect(this.destination);
    this.inputs.set(id,source);
   }catch(error){this.fail(error);}
  }
 }
 async start(screenTrack=null){
  const message=recordingSupport(this.env);if(message)throw new Error(message);
  if(this.started)throw new Error('Yozuv allaqachon boshlangan.');
  if(screenTrack&&screenTrack.readyState!=='live')throw new Error('Ekran ulashish allaqachon to‘xtagan.');
  this.started=true;this.created=Date.now();this.sessionId=crypto.randomUUID();
  this.startedWithVideo=hasActiveRoomVideo(this.room,screenTrack);
  this.hadVideo=this.startedWithVideo;
  this.done=new Promise(resolve=>{this.resolveDone=resolve;});
  const canComposite=!screenTrack&&(typeof this.compositorFactory==='function'||typeof this.env.document?.createElement==='function');
  const videoEnabled=Boolean(screenTrack||canComposite);
  const candidates=videoEnabled?['video/webm;codecs=vp8,opus','video/webm']:['audio/webm;codecs=opus','audio/webm','video/webm;codecs=vp8,opus','video/webm'];
  this.mime=candidates.find(type=>this.env.MediaRecorder.isTypeSupported(type));
  if(!this.mime)throw new Error('Brauzer WebM yozuv formatini qo‘llamaydi.');
  try{
   const first=await this.preparePart();
   this.context=new this.env.AudioContext();await this.context.resume();
   this.destination=this.context.createMediaStreamDestination();
   if(canComposite){
    this.compositor=this.compositorFactory?this.compositorFactory(this.room,this.env):createRoomCompositor(this.room,this.env);
   }
   const videoTrack=screenTrack||this.compositor?.track||null;
   this.stream=new this.env.MediaStream([...(videoTrack?[videoTrack]:[]),...this.destination.stream.getAudioTracks()]);
   this.screen=screenTrack;
   this.syncTracks=()=>{this.noteVideoPresence();this.syncAudio();this.compositor?.sync();};
   this.onRemoteSubscribed=(track,publication)=>{
    const media=track?.mediaStreamTrack;
    if(media?.kind==='audio'&&media.readyState==='live')this.extraAudio.set(media.id,{track,publication});
    if(media?.kind==='video'&&media.readyState==='live')this.hadVideo=true;
    this.syncTracks();
   };
   this.onRemoteUnsubscribed=track=>{
    const id=track?.mediaStreamTrack?.id;
    if(id)this.extraAudio.delete(id);
    this.syncTracks();
   };
   this.handlers=[
    [RoomEvent.TrackSubscribed,this.onRemoteSubscribed],
    [RoomEvent.TrackUnsubscribed,this.onRemoteUnsubscribed],
    [RoomEvent.LocalTrackPublished,this.syncTracks],
    [RoomEvent.LocalTrackUnpublished,this.syncTracks],
    [RoomEvent.TrackMuted,this.syncTracks],
    [RoomEvent.TrackUnmuted,this.syncTracks],
    [RoomEvent.ParticipantDisconnected,this.syncTracks],
   ];
   for(const [event,handler] of this.handlers)this.room.on(event,handler);
   this.syncTracks();
   if(this.failure)throw this.failure;
   if(screenTrack){
    if(screenTrack.readyState!=='live')throw new Error('Ekran ulashish allaqachon to‘xtagan.');
    this.screenEnded=()=>{this.stop();};screenTrack.addEventListener('ended',this.screenEnded,{once:true});
   }
   this.running=true;this.launch(first);
  }catch(error){
   this.failure??=error;this.startFailed=true;this.requestStop();await this.done;throw error;
  }
 }
 async preparePart(){
  const metadata={id:crypto.randomUUID(),roomId:this.roomId,created:Date.now(),mime:this.mime,
   mediaMode:this.resolveMediaMode(),
   sessionId:this.sessionId,sessionCreated:this.created,part:this.parts.length+1};
  const sink=await this.storeFactory(metadata);
  const part={...metadata,sink,bytes:0,queue:Promise.resolve(),started:false,pausedAt:null,pausedTotalMs:0};
  part.done=new Promise(resolve=>{part.resolve=resolve;});this.parts.push(part);return part;
 }
 launch(part){
  const options={mimeType:this.mime,audioBitsPerSecond:64000};
  if(this.stream.getTracks().some(track=>track.kind==='video'))options.videoBitsPerSecond=900000;
  const recorder=new this.env.MediaRecorder(this.stream,options);
  part.recorder=recorder;part.startAt=Date.now();this.current=part;this.recorder=recorder;this.sink=part.sink;
  recorder.ondataavailable=({data})=>this.enqueue(data,part);
  recorder.onerror=event=>{part.failed=true;this.fail(new Error(event.error?.message||'Video yozishda xato yuz berdi.'));};
  recorder.onstop=()=>{
   part.endedAt=Date.now();this.finishPart(part);
   if(!part.rotated&&!this.stopRequested)this.requestStop();
  };
  recorder.start(1000);part.started=true;
 }
 enqueue(blob,part=this.current){
  if(!blob?.size||part.writeFailed)return;
  part.bytes+=blob.size;this.pendingBytes+=blob.size;
  part.queue=part.queue.then(async()=>{if(!part.writeFailed)await part.sink.append(blob);})
   .catch(error=>{part.writeFailed=true;part.failed=true;this.fail(error);})
   .finally(()=>{this.pendingBytes-=blob.size;});
  this.writeChain=part.queue;
  if(this.pendingBytes>this.maxPendingBytes)this.fail(new Error('Diskka yozish sekinlashdi. Yozuv xotirani to‘ldirmaslik uchun to‘xtatildi.'));
  else if(part===this.current&&part.bytes>=this.maxPartBytes)this.rotate(part);
 }
 rotate(previous){
  if(this.rotation||this.stopRequested||this.failure||this.paused||previous!==this.current)return;
  const job=(async()=>{
   try{
    const next=await this.preparePart();
    if(this.stopRequested||this.failure||(this.screen&&this.screen.readyState!=='live')){await this.finishPart(next);return;}
    // Begin the next encoder before stopping the old one; do not wait for its disk finalization.
    this.launch(next);previous.rotated=true;this.stopPart(previous);
   }catch(error){this.fail(error);}
  })();
  this.rotation=job;
  job.then(()=>{
   if(this.rotation===job)this.rotation=null;
   if(!this.stopRequested&&this.current?.bytes>=this.maxPartBytes)this.rotate(this.current);
  });
 }
 pause(){
  if(!this.started||!this.running||this.stopRequested||this.paused)return false;
  const part=this.current;
  if(!part?.recorder||part.recorder.state!=='recording')return false;
  if(typeof part.recorder.pause!=='function')throw new Error('Bu brauzer yozuvni pauza qilishni qo‘llamaydi.');
  part.recorder.pause();
  this.paused=true;
  part.pausedAt=Date.now();
  this.inform({final:false,paused:true,sessionId:this.sessionId});
  return true;
 }
 resume(){
  if(!this.started||!this.running||this.stopRequested||!this.paused)return false;
  const part=this.current;
  if(!part?.recorder||part.recorder.state!=='paused')return false;
  if(typeof part.recorder.resume!=='function')throw new Error('Bu brauzer yozuvni davom ettirishni qo‘llamaydi.');
  part.recorder.resume();
  const now=Date.now();
  if(part.pausedAt!==null){part.pausedTotalMs+=Math.max(0,now-part.pausedAt);part.pausedAt=null;}
  this.paused=false;
  this.inform({final:false,paused:false,sessionId:this.sessionId});
  if(part.bytes>=this.maxPartBytes)this.rotate(part);
  return true;
 }
 stopPart(part){
  if(part.recorder&&['recording','paused'].includes(part.recorder.state)){
   try{part.recorder.stop();}catch(error){part.failed=true;this.failure??=error;this.finishPart(part);}
  }else if(!part.started)this.finishPart(part);
 }
 fail(error){this.failure??=error;this.requestStop();}
 requestStop(){
  this.stopRequested=true;this.running=false;this.paused=false;
  for(const part of this.parts)this.stopPart(part);
  this.complete();
 }
 async inform(value){try{await this.notify(value);}catch(error){try{this.onError(error);}catch{}}}
 finishPart(part){
  if(part.finalizing)return part.finalizing;
  part.finalizing=(async()=>{
   try{
    await part.queue;
    this.noteVideoPresence();
    const endAt=part.endedAt??Date.now();
    const pausedMs=(part.pausedTotalMs||0)+(part.pausedAt!==null?Math.max(0,endAt-part.pausedAt):0);
    await part.sink.finish({failed:Boolean(part.failed||this.failure),
     mediaMode:this.resolveMediaMode(),
     durationMs:part.started?Math.max(0,endAt-part.startAt-pausedMs):0,discardIfEmpty:true});
    if(part.rotated&&!this.failure)await this.inform({final:false,part:part.part,sessionId:this.sessionId});
   }catch(error){part.failed=true;this.fail(error);}
   finally{
    if(part.recorder){part.recorder.ondataavailable=null;part.recorder.onstop=null;part.recorder.onerror=null;}
    part.resolve();
   }
  })();return part.finalizing;
 }
 complete(){
  if(this.completing)return this.completing;
  this.completing=(async()=>{
   try{
    await this.rotation;
    for(const part of this.parts)this.stopPart(part);
    await Promise.all(this.parts.map(part=>part.done));
   }catch(error){this.failure??=error;}
   finally{
    try{await this.cleanup();}catch(error){this.failure??=error;}
    if(this.failure&&!this.startFailed){try{this.onError(new Error('Yozuv to‘liq yakunlanmadi. Saqlangan qismlar lokal ro‘yxatda qoladi. '+(this.failure.message||'')));}catch{}}
    await this.inform({final:true,sessionId:this.sessionId});this.resolveDone();
   }
  })();return this.completing;
 }
 stop(){if(!this.started)return Promise.resolve();this.requestStop();return this.done;}
 cleanup(){
  if(this.cleaning)return this.cleaning;
  this.cleaning=(async()=>{
   for(const [event,handler] of this.handlers||[])this.room.off(event,handler);
   this.screen?.removeEventListener('ended',this.screenEnded);
   try{this.compositor?.stop();}catch{}
   this.extraAudio.clear();
   this.inputs.forEach(input=>input.disconnect());this.inputs.clear();
   this.destination?.stream.getTracks().forEach(track=>track.stop());
   if(this.context&&this.context.state!=='closed')await this.context.close();
  })();return this.cleaning;
 }
}
