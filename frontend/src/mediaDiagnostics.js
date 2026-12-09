import {RoomEvent} from 'livekit-client';
const finite=value=>Number.isFinite(value)?value:null;
const round=value=>value==null?null:Math.round(value*100)/100;
const difference=(now,before,key)=>Number.isFinite(now[key])&&Number.isFinite(before?.[key])?Math.max(0,now[key]-before[key]):null;
export function summarizeRtp(stat,before,side,source,capture={}){
 const dt=before&&stat.timestamp>before.timestamp?(stat.timestamp-before.timestamp)/1000:null;
 const kind=stat.kind||stat.mediaType;
 const bytes=difference(stat,before,side==='send'?'bytesSent':'bytesReceived');
 const received=difference(stat,before,'packetsReceived'),lost=difference(stat,before,'packetsLost');
 const frames=difference(stat,before,side==='send'?'framesEncoded':'framesDecoded');
 const encoded=difference(stat,before,'totalEncodeTime');
 const decoded=difference(stat,before,'totalDecodeTime');
 const emitted=difference(stat,before,'jitterBufferEmittedCount'),buffered=difference(stat,before,'jitterBufferDelay');
 const concealed=difference(stat,before,'concealedSamples'),samples=difference(stat,before,'totalSamplesReceived');
 return {side,source,kind,interval_seconds:dt,layer:/^[A-Za-z0-9]{1,8}$/.test(stat.rid||'')?stat.rid:'single',capture_fps:finite(capture.fps),surface:capture.surface||null,preview_fps:finite(capture.previewFPS),preview_dropped_pct:finite(capture.previewDropped),kbps:dt&&bytes!=null?bytes*8/dt/1000:null,
  fps:dt&&frames!=null?frames/dt:null,loss_pct:received!=null&&lost!=null&&received+lost>0?lost*100/(received+lost):null,
  concealed_pct:samples>0&&concealed!=null?concealed*100/samples:null,
  jitter_ms:Number.isFinite(stat.jitter)?stat.jitter*1000:null,
  freezes:difference(stat,before,'freezeCount'),
  encode_ms:frames>0&&encoded!=null?encoded*1000/frames:null,
  decode_ms:frames>0&&decoded!=null?decoded*1000/frames:null,
  buffer_ms:emitted>0&&buffered!=null?buffered*1000/emitted:null,
  feedback_loss_pct:finite(capture.feedbackLoss),feedback_rtt_ms:finite(capture.feedbackRTT),
  limitation:['cpu','bandwidth','other','none'].includes(stat.qualityLimitationReason)?stat.qualityLimitationReason:null,
  width:finite(stat.frameWidth),height:finite(stat.frameHeight)};
}
function privateAddress(value){
 return /^(10\.|192\.168\.|127\.|169\.254\.)/.test(value||'')||/^172\.(1[6-9]|2\d|3[01])\./.test(value||'');
}
export function safeNetworkStats(report){
 const rows=[...report.values()],transport=rows.find(x=>x.type==='transport'&&x.selectedCandidatePairId);
 const pair=transport?report.get(transport.selectedCandidatePairId):rows.find(x=>x.type==='candidate-pair'&&x.state==='succeeded'&&(x.nominated||x.selected));
 if(!pair)return null;
 const local=report.get(pair.localCandidateId),remote=report.get(pair.remoteCandidateId);
 return {rtt_ms:Number.isFinite(pair.currentRoundTripTime)?pair.currentRoundTripTime*1000:null,
  available_kbps:Number.isFinite(pair.availableOutgoingBitrate)?pair.availableOutgoingBitrate/1000:null,
  protocol:['udp','tcp'].includes(local?.protocol)?local.protocol:'unknown',
  route:local?.candidateType==='relay'||remote?.candidateType==='relay'?'relay':privateAddress(remote?.address||remote?.ip)?'local-network':'other'};
}
const max=(rows,key)=>{const values=rows.map(x=>x[key]).filter(Number.isFinite);return values.length?round(Math.max(...values)):null;};
const min=(rows,key)=>{const values=rows.map(x=>x[key]).filter(Number.isFinite);return values.length?round(Math.min(...values)):null;};
const avg=(rows,key)=>{const values=rows.map(x=>x[key]).filter(Number.isFinite);return values.length?round(values.reduce((a,b)=>a+b,0)/values.length):null;};
export function longestZeroFrameInterval(rows,key){
 let longest=0,current=0;
 for(const row of rows){
  if(row[key]===0&&row.interval_seconds>0)current+=row.interval_seconds;
  else current=0;
  longest=Math.max(longest,current);
 }
 return round(longest);
}
export function diagnosticSummary(samples,events,seconds){
 const streams=new Map(),networks=[];
 for(const sample of samples){
  for(const stream of sample.streams){
   const key=[stream.side,stream.source,stream.kind,stream.layer||'single'].join('/');
   if(!streams.has(key))streams.set(key,[]);
   streams.get(key).push({...stream,at:sample.at,lag:sample.lag_ms,hidden:sample.hidden,paused:sample.paused});
  }
  networks.push(...sample.networks);
 }
 return {version:2,timeline_columns:['second','fps','capture_fps','preview_fps','loss_pct','concealed_pct','main_thread_lag_ms','page_hidden','paused_tracks'],seconds:round(seconds),samples:samples.length,
  recording_samples:samples.filter(x=>x.recording).length,hidden_page_samples:samples.filter(x=>x.hidden).length,paused_video_samples:samples.reduce((n,x)=>n+(x.paused||0),0),
  main_thread_delay_max_ms:max(samples,'lag_ms'),heap_max_mb:max(samples,'heap_mb'),
  connection_events:events,
  network:{rtt_max_ms:max(networks,'rtt_ms'),available_min_kbps:min(networks,'available_kbps'),
   protocols:[...new Set(networks.map(x=>x.protocol))],routes:[...new Set(networks.map(x=>x.route))]},
  streams:[...streams.entries()].map(([label,rows])=>({label,kbps_avg:avg(rows,'kbps'),fps_avg:avg(rows,'fps'),fps_min:min(rows,'fps'),
   zero_frame_max_seconds:longestZeroFrameInterval(rows,'fps'),preview_zero_frame_max_seconds:longestZeroFrameInterval(rows,'preview_fps'),
   timeline:rows.map(x=>[round(x.at),round(x.fps),round(x.capture_fps),round(x.preview_fps),round(x.loss_pct),round(x.concealed_pct),round(x.lag),Boolean(x.hidden),x.paused||0]),
   loss_max_pct:max(rows,'loss_pct'),concealed_max_pct:max(rows,'concealed_pct'),jitter_max_ms:max(rows,'jitter_ms'),
   freezes:rows.reduce((sum,x)=>sum+(x.freezes||0),0),encode_max_ms:max(rows,'encode_ms'),decode_max_ms:max(rows,'decode_ms'),buffer_max_ms:max(rows,'buffer_ms'),
   feedback_loss_max_pct:max(rows,'feedback_loss_pct'),feedback_rtt_max_ms:max(rows,'feedback_rtt_ms'),
   limitations:[...new Set(rows.map(x=>x.limitation).filter(Boolean))],capture_fps_avg:avg(rows,'capture_fps'),preview_fps_avg:avg(rows,'preview_fps'),preview_dropped_max_pct:max(rows,'preview_dropped_pct'),surfaces:[...new Set(rows.map(x=>x.surface).filter(Boolean))],width:max(rows,'width'),height:max(rows,'height')})),
  stats_errors:samples.reduce((sum,x)=>sum+x.errors,0)};
}

const histories=new WeakMap();
// Bounded event history only; no polling, identities, tokens, SDP or media.
export function watchMediaEvents(room){
 const rows=[],handlers=[];
 const push=(state,extra={})=>{rows.push({time:performance.now(),state,...extra});if(rows.length>60)rows.shift();};
 const bind=(event,callback)=>{room.on(event,callback);handlers.push([event,callback]);};
 for(const event of [RoomEvent.Connected,RoomEvent.Reconnecting,RoomEvent.SignalReconnecting,RoomEvent.Reconnected,RoomEvent.Disconnected])
  bind(event,reason=>push(event,Number.isInteger(reason)?{reason}:{}));
 for(const event of [RoomEvent.LocalTrackPublished,RoomEvent.LocalTrackUnpublished])
  bind(event,publication=>push(event,{source:publication.source}));
 bind(RoomEvent.ConnectionQualityChanged,(quality,participant)=>{if(participant===room.localParticipant)push('localQuality',{quality});});
 histories.set(room,rows);
 return ()=>{for(const [event,callback] of handlers)room.off(event,callback);histories.delete(room);};
}
export function recentMediaEvents(room){
 const now=performance.now();
 return (histories.get(room)||[]).map(({time,...row})=>({...row,seconds_before_report:round((now-time)/1000)}));
}
export function localTrackSnapshot(room){
 return [...room.localParticipant.trackPublications.values()].map(publication=>{
  const track=publication.track,media=track?.mediaStreamTrack,settings=media?.getSettings?.()||{};
  return {source:publication.source,published_muted:publication.isMuted,ready_state:media?.readyState||'missing',
   capture_muted:media?.muted??null,content_hint:media?.contentHint||null,
   width:finite(settings.width),height:finite(settings.height),configured_fps:finite(settings.frameRate),
   elements:(track?.attachedElements||[]).map(element=>({paused:element.paused,ready_state:element.readyState,
    width:finite(element.videoWidth),height:finite(element.videoHeight)}))};
 });
}

export function startMediaDiagnosis(room,{recording=()=>false,seconds=45,onTick=()=>{},onComplete=()=>{}}={}){
 let stopped=false,timer,previous=new Map(),started=performance.now(),loopPrevious=started,loopLag=0;
 const lagTimer=setInterval(()=>{const now=performance.now();loopLag=Math.max(loopLag,now-loopPrevious-1000,0);loopPrevious=now;},1000);
 const samples=[],events=[{at:0,state:room.state}],handlers=[];
 for(const event of [RoomEvent.Reconnecting,RoomEvent.SignalReconnecting,RoomEvent.Reconnected,RoomEvent.Disconnected]){
  const callback=()=>{if(events.length<50)events.push({at:round((performance.now()-started)/1000),state:event});};
  room.on(event,callback);handlers.push([event,callback]);
 }
 function finish(){
  if(stopped)return;
  stopped=true;clearTimeout(timer);clearInterval(lagTimer);for(const [event,callback] of handlers)room.off(event,callback);
  onComplete({...diagnosticSummary(samples,events,(performance.now()-started)/1000),measured_at_utc:new Date().toISOString(),recent_media_events:recentMediaEvents(room),local_tracks:localTrackSnapshot(room)});
 }
 async function tick(){
  if(stopped)return;
  const now=performance.now(),sample={at:(now-started)/1000,streams:[],networks:[],errors:0,recording:recording(),hidden:document.visibilityState!=='visible',paused:0,
   lag_ms:loopLag,heap_mb:finite(performance.memory?.usedJSHeapSize)?performance.memory.usedJSHeapSize/1048576:null};
  loopLag=0;
  const next=new Map();
  const participants=[room.localParticipant,...room.remoteParticipants.values()];
  for(let index=0;index<participants.length;index++){
   for(const publication of participants[index].trackPublications.values()){
    const track=publication.track;
    if(!track?.getRTCStatsReport)continue;
    if(track.kind==='video'&&track.streamState==='paused')sample.paused++;
    try{
     let timeout;
     const report=await Promise.race([track.getRTCStatsReport(),new Promise((_,reject)=>{timeout=setTimeout(()=>reject(new Error('stats timeout')),1500);})]).finally(()=>clearTimeout(timeout));
     if(!report)continue;
     const network=safeNetworkStats(report);if(network)sample.networks.push(network);
     for(const stat of report.values()){
      if(stat.type!=='outbound-rtp'&&stat.type!=='inbound-rtp')continue;
      const key=index+':'+publication.trackSid+':'+stat.id;
      const side=stat.type==='outbound-rtp'?'send':'receive';
      const mediaSource=report.get(stat.mediaSourceId);
      const settings=track.mediaStreamTrack?.getSettings?.()||{};
      const feedback=stat.remoteId?report.get(stat.remoteId):null;
      const capture={feedbackLoss:Number.isFinite(feedback?.fractionLost)?feedback.fractionLost*100:null,feedbackRTT:Number.isFinite(feedback?.roundTripTime)?feedback.roundTripTime*1000:null,fps:mediaSource?.framesPerSecond,surface:['browser','window','monitor'].includes(settings.displaySurface)?settings.displaySurface:null};
      if(side==='send'&&stat.kind==='video'){
       const element=track.attachedElements?.find(element=>typeof element.getVideoPlaybackQuality==='function');
       if(element){
        const quality=element.getVideoPlaybackQuality(),previewKey='preview:'+key;
        const current={timestamp:performance.now(),total:quality.totalVideoFrames,dropped:quality.droppedVideoFrames};
        const before=previous.get(previewKey),delta=current.total-(before?.total??current.total);
        capture.previewFPS=before&&current.timestamp>before.timestamp?delta*1000/(current.timestamp-before.timestamp):null;
        capture.previewDropped=before&&delta>0?(current.dropped-before.dropped)*100/delta:null;
        next.set(previewKey,current);
       }
      }
      sample.streams.push(summarizeRtp(stat,previous.get(key),side,publication.source,capture));
      next.set(key,stat);
     }
    }catch{sample.errors++;}
   }
  }
  if(stopped)return;
  previous=next;samples.push(sample);onTick(Math.min(seconds,Math.floor((performance.now()-started)/1000)));
  if(performance.now()-started>=seconds*1000)finish();
  else timer=setTimeout(tick,1000);
 }
 timer=setTimeout(tick,1000);
 return {stop:finish,cancel(){if(stopped)return;stopped=true;clearTimeout(timer);clearInterval(lagTimer);for(const [event,callback] of handlers)room.off(event,callback);}};
}
