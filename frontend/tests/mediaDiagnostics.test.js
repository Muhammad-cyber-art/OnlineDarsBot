import {EventEmitter} from 'node:events';
import {RoomEvent} from 'livekit-client';
import test from 'node:test';
import assert from 'node:assert/strict';
import {summarizeRtp,safeNetworkStats,diagnosticSummary,longestZeroFrameInterval,watchMediaEvents,recentMediaEvents,localTrackSnapshot} from '../src/mediaDiagnostics.js';
test('loss and concealment use interval counters rather than lifetime totals',()=>{
 const before={timestamp:1000,packetsReceived:1000,packetsLost:10,bytesReceived:10000,concealedSamples:100,totalSamplesReceived:1000};
 const current={timestamp:2000,type:'inbound-rtp',kind:'audio',packetsReceived:1090,packetsLost:20,bytesReceived:12000,concealedSamples:150,totalSamplesReceived:2000,jitter:.02};
 const value=summarizeRtp(current,before,'receive','microphone');
 assert.equal(value.loss_pct,10);assert.equal(value.concealed_pct,5);assert.equal(value.kbps,16);assert.equal(value.jitter_ms,20);
});
test('encoder CPU limitation and time per encoded frame remain visible',()=>{
 const value=summarizeRtp({timestamp:2000,kind:'video',framesEncoded:20,totalEncodeTime:.4,qualityLimitationReason:'cpu'},
  {timestamp:1000,framesEncoded:10,totalEncodeTime:.1},'send','screen_share');
 assert.equal(value.fps,10);assert.ok(Math.abs(value.encode_ms-30)<.001);assert.equal(value.limitation,'cpu');
});
test('report exposes transport category without IP addresses or candidate credentials',()=>{
 const report=new Map([
  ['transport',{type:'transport',selectedCandidatePairId:'pair'}],
  ['pair',{type:'candidate-pair',currentRoundTripTime:.035,availableOutgoingBitrate:1500000,localCandidateId:'local',remoteCandidateId:'remote'}],
  ['local',{protocol:'udp',candidateType:'host',address:'192.168.43.111',usernameFragment:'secret'}],
  ['remote',{candidateType:'host',address:'192.168.43.206'}]
 ]);
 const network=safeNetworkStats(report);
 assert.equal(network.route,'local-network');assert.equal(network.rtt_ms,35);
 const text=JSON.stringify(diagnosticSummary([{streams:[],networks:[network],errors:0,recording:true,lag_ms:10}],[],1));
 assert.equal(text.includes('192.168'),false);assert.equal(text.includes('secret'),false);assert.equal(text.includes('candidateId'),false);
});
test('first sample does not manufacture loss or bitrate without a baseline',()=>{
 const value=summarizeRtp({timestamp:1000,kind:'audio',packetsLost:50,packetsReceived:100},undefined,'receive','microphone');
 assert.equal(value.loss_pct,null);assert.equal(value.kbps,null);
});

test('short freezes remain visible even when average FPS looks acceptable',()=>{
 const base={side:'send',source:'screen_share',kind:'video',layer:'single',interval_seconds:1};
 const samples=[15,0,0,15].map((fps,index)=>({at:index+1,lag_ms:0,streams:[{...base,fps,preview_fps:fps}],networks:[],errors:0}));
 const report=diagnosticSummary(samples,[],4);
 assert.equal(report.streams[0].fps_avg,7.5);
 assert.equal(report.streams[0].fps_min,0);
 assert.equal(report.streams[0].zero_frame_max_seconds,2);
 assert.deepEqual(report.streams[0].timeline.map(x=>x[1]),[15,0,0,15]);
 assert.equal(longestZeroFrameInterval([{fps:0,interval_seconds:1},{fps:null,interval_seconds:1},{fps:0,interval_seconds:1}],'fps'),1);
});
test('receiver decode and jitter buffer delay use interval counters',()=>{
 const before={timestamp:1000,framesDecoded:100,totalDecodeTime:1,jitterBufferDelay:10,jitterBufferEmittedCount:100};
 const now={timestamp:2000,kind:'video',framesDecoded:110,totalDecodeTime:1.2,jitterBufferDelay:12,jitterBufferEmittedCount:110};
 const value=summarizeRtp(now,before,'receive','screen_share');
 assert.ok(Math.abs(value.decode_ms-20)<.001);assert.equal(value.buffer_ms,200);
 const sender=summarizeRtp({timestamp:2000,kind:'video'},undefined,'send','screen_share',{feedbackLoss:12,feedbackRTT:80});
 assert.equal(sender.feedback_loss_pct,12);assert.equal(sender.feedback_rtt_ms,80);
});

test('reconnect history survives until diagnosis and stays bounded without user identities',()=>{
 const room=new EventEmitter();room.localParticipant={identity:'private-identity'};
 const release=watchMediaEvents(room);
 room.emit(RoomEvent.SignalReconnecting);
 room.emit(RoomEvent.Reconnecting);
 room.emit(RoomEvent.Disconnected,2);
 let history=recentMediaEvents(room);
 assert.deepEqual(history.map(x=>x.state),['signalReconnecting','reconnecting','disconnected']);
 assert.equal(history[2].reason,2);
 room.emit(RoomEvent.ConnectionQualityChanged,'poor',{identity:'other-private-user'});
 assert.equal(recentMediaEvents(room).length,3);
 for(let i=0;i<100;i++)room.emit(RoomEvent.Reconnected);
 assert.equal(recentMediaEvents(room).length,60);
 assert.equal(JSON.stringify(recentMediaEvents(room)).includes('private'),false);
 release();assert.equal(room.listenerCount(RoomEvent.Reconnecting),0);
});
test('missing or detached teacher preview is reported without serializing track objects',()=>{
 const room={localParticipant:{trackPublications:new Map([['private-sid',{source:'screen_share',isMuted:false,
 track:{mediaStreamTrack:{id:'private-id',readyState:'live',muted:false,getSettings:()=>({width:1280,height:720,frameRate:15,deviceId:'private-device'})},attachedElements:[]}}]])}};
 const snapshot=localTrackSnapshot(room);
 assert.equal(snapshot[0].ready_state,'live');assert.deepEqual(snapshot[0].elements,[]);
 assert.equal(JSON.stringify(snapshot).includes('private'),false);
});
