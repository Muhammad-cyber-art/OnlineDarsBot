import test from 'node:test';
import assert from 'node:assert/strict';
import {initials,filterParticipants,participantPresentation} from '../src/roomPresentation.js';

test('disconnected room never presents cached participants as online or speaking',()=>{
 const state=participantPresentation({role:'teacher'},{isSpeaking:true,isMicrophoneEnabled:true},false);
 assert.equal(state.online,false);assert.equal(state.speaking,false);
 assert.match(state.status,/tekshirilmagan/);
});
test('room membership alone does not imply an online participant',()=>{
 const state=participantPresentation({role:'teacher'},null,true);
 assert.equal(state.online,false);assert.equal(state.speaking,false);
 assert.match(state.status,/xonada emas/);
});
test('live audio activity distinguishes speaking, muted and open microphones',()=>{
 assert.equal(participantPresentation({}, {isSpeaking:true,isMicrophoneEnabled:true},true).speaking,true);
 const muted=participantPresentation({}, {isSpeaking:true,isMicrophoneEnabled:false},true);
 assert.equal(muted.speaking,false);assert.equal(muted.online,true);
 assert.equal(participantPresentation({}, {isSpeaking:false,isMicrophoneEnabled:false},true).icon,'micOff');
 assert.equal(participantPresentation({}, {isSpeaking:false,isMicrophoneEnabled:true},true).icon,'mic');
});
test('search is case-insensitive and retains original participant order',()=>{
 const members=[{id:1,name:'Aziza Salimova'},{id:2,name:'Sardor Aliyev'},{id:3,name:'AZIZA Karimova'}];
 assert.deepEqual(filterParticipants(members,'  aZiZa ').map(x=>x.id),[1,3]);
 assert.deepEqual(filterParticipants(members,'no-such-name'),[]);
 assert.deepEqual(filterParticipants(members,''),members);
});
test('avatar initials handle spaces, empty names and Unicode',()=>{
 assert.equal(initials('  Aziza   Salimova  '),'AS');
 assert.equal(initials(''),'?');assert.equal(initials('O‘tkir'),'O');
 assert.equal(initials('𐐀bek Aliyev'),'𐐀A');
});
