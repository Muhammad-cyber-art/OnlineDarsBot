import test from 'node:test';
import assert from 'node:assert/strict';
import {Track} from 'livekit-client';
import {toggleCamera} from '../src/mediaPolicy.js';
test('camera uses a bounded profile without enabling microphone or screen',async()=>{
 const calls=[];
 const participant={permissions:{canPublish:true,canPublishSources:[Track.sourceToProto(Track.Source.Camera)]},
  setCameraEnabled:async(...args)=>calls.push(args),
  setMicrophoneEnabled(){throw new Error('Unexpected microphone');},setScreenShareEnabled(){throw new Error('Unexpected screen');}};
 await toggleCamera(participant);
 assert.equal(calls.length,1);assert.equal(calls[0][0],true);
 assert.deepEqual(calls[0][1].resolution,{width:640,height:360,frameRate:15});
 assert.equal(calls[0][2].videoEncoding.maxBitrate,500000);assert.equal(calls[0][2].simulcast,false);
});
test('camera denial is enforced before opening capture; stopping remains allowed',async()=>{
 const calls=[];const participant={permissions:{canPublish:false},setCameraEnabled:async value=>calls.push(value)};
 await assert.rejects(toggleCamera(participant),/Kamera ruxsati/);assert.equal(calls.length,0);
 participant.isCameraEnabled=true;await toggleCamera(participant);assert.deepEqual(calls,[false]);
});
