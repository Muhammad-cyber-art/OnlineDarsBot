import test from 'node:test';
import assert from 'node:assert/strict';
import {parseInviteInput} from '../src/invite.js';
const token='a'.repeat(32),payload='join_1_'+token+'_'+'b'.repeat(16);
test('smart invitation is submitted without manually entering a key',()=>{
 assert.deepEqual(parseInviteInput('https://t.me/test_bot?start='+payload),{payload,key:''});
});
test('old full invitation message extracts the key automatically',()=>{
 assert.deepEqual(parseInviteInput('Dars\nhttps://t.me/test_bot?start=join_'+token+'\nAccessKey: Saved_key-12'),{payload:'join_'+token,key:'Saved_key-12'});
});
test('explicit backup key and plain legacy token are supported',()=>{
 assert.deepEqual(parseInviteInput(token,'ManualKey'),{token,key:'ManualKey'});
});
test('malformed or unrelated URLs are rejected',()=>{
 assert.throws(()=>parseInviteInput('https://example.com/other'));
 assert.throws(()=>parseInviteInput('not an invitation'));
});
