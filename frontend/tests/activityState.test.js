import test from 'node:test';
import assert from 'node:assert/strict';
import {ACTIVITY_TOPIC,mergeMessages,serverActivityEvent,canMarkChatRead} from '../src/room/activityState.js';

test('message reconciliation deduplicates pages, preserves ordering and bounds memory',()=>{
 const result=mergeMessages([{id:2,text:'old'},{id:1,text:'first'}],[{id:2,text:'same id updated'},{id:3,text:'new'}]);
 assert.deepEqual(result.map(message=>message.id),[1,2,3]);
 assert.equal(result[1].text,'same id updated');
 assert.equal(mergeMessages([],Array.from({length:1000},(_,id)=>({id}))).length,500);
});
test('participant-published invalidations are ignored even with the correct topic',()=>{
 assert.equal(serverActivityEvent(new Uint8Array(),{identity:'untrusted'},ACTIVITY_TOPIC),false);
 assert.equal(serverActivityEvent(new Uint8Array(),undefined,'other'),false);
 assert.equal(serverActivityEvent(new Uint8Array(),undefined,ACTIVITY_TOPIC),true);
});
test('read receipts require an open visible chat scrolled to the latest message',()=>{
 const visible={panel:'chat',visible:true,atBottom:true,latestId:20,lastReadId:10};
 assert.equal(canMarkChatRead(visible),true);
 for(const value of [{panel:'queue'},{visible:false},{atBottom:false},{lastReadId:20}]){
  assert.equal(canMarkChatRead({...visible,...value}),false);
 }
});
