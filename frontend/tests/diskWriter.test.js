import test from 'node:test';
import assert from 'node:assert/strict';
import {DiskWriter} from '../src/diskWriter.js';
test('OPFS writer retries partial writes, appends to one file and flushes each chunk',async()=>{
 const writes=[];let flushed=0,closed=0;
 const handle={getSize:()=>0,write(bytes,{at}){const count=Math.min(2,bytes.length);writes.push([at,...bytes.subarray(0,count)]);return count;},flush(){flushed++;},close(){closed++;}};
 const storage={getDirectory:async()=>({getDirectoryHandle:async()=>({getFileHandle:async()=>({createSyncAccessHandle:async()=>handle})})})};
 const writer=new DiskWriter();await writer.open(storage,'one-file');
 writer.append(Uint8Array.from([1,2,3,4,5]).buffer);writer.append(Uint8Array.from([6,7]).buffer);
 assert.deepEqual(writes,[[0,1,2],[2,3,4],[4,5],[5,6,7]]);assert.equal(flushed,2);
 writer.close();writer.close();assert.equal(closed,1);assert.equal(writer.offset,7);
});
test('zero-length disk progress and existing files fail explicitly',async()=>{
 const writer=new DiskWriter();writer.handle={write:()=>0};writer.offset=0;
 assert.throws(()=>writer.append(new Uint8Array([1]).buffer),/no progress/);
 let closed=false;
 await assert.rejects(writer.open({getDirectory:async()=>({getDirectoryHandle:async()=>({getFileHandle:async()=>({createSyncAccessHandle:async()=>({getSize:()=>10,close(){closed=true;}})})})})},'existing'),/already exists/);
 assert.equal(closed,true);
});
