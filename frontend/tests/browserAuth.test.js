import test from 'node:test';
import assert from 'node:assert/strict';
import {BROWSER_LOGIN_KEY,readBrowserLogin} from '../src/browserAuth.js';
const now=Date.now();
function storage(value){
 let text=JSON.stringify(value);
 return {getItem(){return text;},removeItem(key){assert.equal(key,BROWSER_LOGIN_KEY);text=null;},get cleared(){return text===null;}};
}
function pending(){return {id:'a'.repeat(32),verifier:'b'.repeat(43),display_code:'123456',expires_at:new Date(now+120000).toISOString(),deep_link:'https://t.me/test_bot?start=login_'+'a'.repeat(32)};}
test('pending browser login survives refresh without placing its verifier into Telegram URL',()=>{
 const saved=pending(),store=storage(saved);
 assert.deepEqual(readBrowserLogin(store,now),saved);
 assert.equal(saved.deep_link.includes(saved.verifier),false);
});
test('expired and malformed requests are discarded',()=>{
 for(const value of [null,{...pending(),expires_at:new Date(now-1).toISOString()},{...pending(),verifier:'short'}]){
  const store=storage(value);assert.equal(readBrowserLogin(store,now),null);
 }
});
test('stored login cannot open a foreign website or a different challenge',()=>{
 for(const link of ['https://evil.example/?start=login_'+'a'.repeat(32),'https://t.me/test_bot?start=login_'+'z'.repeat(32)]){
  const store=storage({...pending(),deep_link:link});assert.equal(readBrowserLogin(store,now),null);assert.equal(store.cleared,true);
 }
});
