import test from 'node:test';
import assert from 'node:assert/strict';
globalThis.sessionStorage={getItem:()=>'',setItem(){},removeItem(){}};
const {api}=await import('../src/api.js');
let captured;
globalThis.fetch=async(path,options)=>{captured={path,...options};return new Response(JSON.stringify({ok:true}),{status:200});};
test('bodyless POST sends an explicit JSON object for token and other commands',async()=>{
 await api('/rooms/example/token','POST');
 assert.equal(captured.body,'{}');
 assert.equal(captured.headers['Content-Type'],'application/json');
});
test('GET remains bodyless',async()=>{
 await api('/rooms');assert.equal(captured.body,undefined);assert.equal(captured.headers['Content-Type'],undefined);
});
test('multipart files are forwarded without overriding their boundary',async()=>{
 const form=new FormData();form.append('file',new Blob(['data']),'test.txt');
 await api('/rooms/example/upload','POST',form);
 assert.equal(captured.body,form);assert.equal(captured.headers['Content-Type'],undefined);
});
