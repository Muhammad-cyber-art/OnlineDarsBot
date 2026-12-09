import test from 'node:test';
import assert from 'node:assert/strict';
import {MediaConnection,disconnectMessage} from '../src/mediaConnection.js';

function room(){
 return {state:'disconnected',connects:[],disconnects:0,
  async connect(url,token){this.connects.push(token);this.state='connected';},
  async disconnect(){this.disconnects++;this.state='disconnected';}};
}
const credentials={url:'wss://rtc.example',token:'one'};
test('rerenders with equivalent credentials never connect again or change tracks',async()=>{
 const fake=room();fake.screenEnabled=true;const c=new MediaConnection(fake);
 await c.set(credentials);
 for(let i=0;i<100;i++)await c.set({...credentials});
 assert.deepEqual(fake.connects,['one']);assert.equal(fake.disconnects,0);assert.equal(fake.screenEnabled,true);
 await c.dispose();
});
test('only the latest queued connection intent starts',async()=>{
 const fake=room(),c=new MediaConnection(fake);
 c.set(credentials);c.set({...credentials,token:'obsolete'});await c.set({...credentials,token:'latest'});
 assert.deepEqual(fake.connects,['latest']);await c.dispose();
});
test('connect and disconnect transitions are serialized',async()=>{
 const fake=room();let release;
 fake.connect=async function(url,token){this.connects.push(token);await new Promise(resolve=>{release=resolve;});this.state='connected';};
 const c=new MediaConnection(fake);c.set(credentials);
 await new Promise(resolve=>setImmediate(resolve));
 const stopped=c.set(null);release();await stopped;
 assert.equal(fake.state,'disconnected');assert.deepEqual(fake.connects,['one']);await c.dispose();
});
test('an obsolete connection error cannot tear down the newer session',async()=>{
 const fake=room();let reject;const errors=[];
 fake.connect=async function(url,token){this.connects.push(token);if(token==='one')await new Promise((_,fail)=>{reject=fail;});this.state='connected';};
 const c=new MediaConnection(fake,error=>errors.push(error));c.set(credentials);
 await new Promise(resolve=>setImmediate(resolve));
 const next=c.set({...credentials,token:'two'});reject(new Error('old failed'));await next;
 assert.deepEqual(errors,[]);assert.equal(fake.state,'connected');assert.deepEqual(fake.connects,['one','two']);await c.dispose();
});
test('unmount aborts and cleans up without a new connect or stale error',async()=>{
 const fake=room();let release;const errors=[];
 fake.connect=async function(url,token){this.connects.push(token);await new Promise(resolve=>{release=resolve;});this.state='connected';};
 const c=new MediaConnection(fake,error=>errors.push(error));c.set(credentials);
 await new Promise(resolve=>setImmediate(resolve));
 const closed=c.dispose();release();await closed;await c.set({...credentials,token:'late'});
 assert.equal(fake.state,'disconnected');assert.deepEqual(errors,[]);assert.deepEqual(fake.connects,['one']);
});
test('duplicate identities and removals are explained without automatic login loops',()=>{
 assert.match(disconnectMessage(2),/alohida hisob/);assert.match(disconnectMessage(4),/chiqarildingiz/);assert.equal(disconnectMessage(1),'');
});
