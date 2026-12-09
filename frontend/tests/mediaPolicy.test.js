import test from 'node:test';
import assert from 'node:assert/strict';
import {Track} from 'livekit-client';
import {canPublishSource,publishScreen,toggleMicrophone,chooseScreenAudio,playbackVolume,recordAudioAllowed} from '../src/mediaPolicy.js';
const permissions=sources=>({canPublish:true,canPublishSources:sources.map(Track.sourceToProto)});
test('screen-only admin publishes screen audio without trying to enable a denied microphone',async()=>{
 const calls=[];const admin={permissions:permissions([Track.Source.ScreenShare,Track.Source.ScreenShareAudio]),
  setScreenShareEnabled:async(enabled,options)=>{calls.push({enabled,options});return 'published';},
  setMicrophoneEnabled:async()=>{throw new Error('Microphone must not be requested');}};
 assert.equal(await publishScreen(admin),'published');assert.equal(calls.length,1);
 assert.equal(calls[0].options.audio,true);assert.equal(canPublishSource(admin,Track.Source.Microphone),false);
 await assert.rejects(toggleMicrophone(admin),/Mikrofon ruxsati/);
});
test('capture asks for only authorized sources, and a revoked screen never opens the picker',async()=>{
 let options;
 const participant={permissions:permissions([Track.Source.ScreenShare]),setScreenShareEnabled:async(_,value)=>{options=value;}};
 await publishScreen(participant);assert.equal(options.audio,false);
 participant.permissions.canPublish=false;
 await assert.rejects(publishScreen(participant),/ruxsati/);
 assert.equal(canPublishSource({permissions:{canPublish:false,canPublishSources:[]}},Track.Source.ScreenShare),false);
 assert.equal(canPublishSource({},Track.Source.ScreenShare),false);
});
test('microphone can always be stopped; enabling requires a current source grant',async()=>{
 const calls=[];const participant={isMicrophoneEnabled:true,permissions:{canPublish:false},setMicrophoneEnabled:async value=>calls.push(value)};
 await toggleMicrophone(participant);assert.deepEqual(calls,[false]);
 participant.isMicrophoneEnabled=false;participant.permissions=permissions([Track.Source.Microphone]);
 await toggleMicrophone(participant);assert.deepEqual(calls,[false,true]);
});
const ref=(identity,role,source=Track.Source.ScreenShareAudio,isLocal=false)=>({
 participant:{identity,isLocal,metadata:JSON.stringify({role})},source,publication:{isMuted:false}
});
test('two screens choose one audio source, with teacher default and independent microphones',()=>{
 const teacher=ref('teacher','teacher'),admin=ref('admin','admin');
 const screens=[{...admin,source:Track.Source.ScreenShare},{...teacher,source:Track.Source.ScreenShare}];
 assert.equal(chooseScreenAudio(screens,[admin,teacher]),'teacher');
 const selected=chooseScreenAudio(screens,[admin,teacher],'admin');assert.equal(selected,'admin');
 assert.deepEqual([teacher,admin].map(item=>playbackVolume(item,selected)),[0,1]);
 assert.equal(playbackVolume(ref('student','student',Track.Source.Microphone),selected),1);
 assert.equal(playbackVolume(ref('admin','admin',Track.Source.ScreenShareAudio,true),selected),0);
});
test('muting is persistent, vanished audio falls back, orphan audio never becomes audible',()=>{
 const teacher=ref('teacher','teacher'),admin=ref('admin','admin');
 const screens=[{...teacher,source:Track.Source.ScreenShare},{...admin,source:Track.Source.ScreenShare}];
 assert.equal(chooseScreenAudio(screens,[teacher,admin],null),null);
 assert.equal(chooseScreenAudio([screens[0]],[teacher,admin],'admin'),'teacher');
 assert.equal(chooseScreenAudio([], [admin]),null);
 teacher.publication.isMuted=true;
 assert.equal(chooseScreenAudio(screens,[teacher,admin]),'admin');
});
test('recordings accept their own screen audio and room microphones, excluding other video audio',()=>{
 assert.equal(recordAudioAllowed({source:Track.Source.ScreenShareAudio},false),false);
 assert.equal(recordAudioAllowed({source:Track.Source.ScreenShareAudio},true),true);
 assert.equal(recordAudioAllowed({source:Track.Source.Microphone},false),true);
});
