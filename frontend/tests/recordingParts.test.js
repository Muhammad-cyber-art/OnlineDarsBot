import test from 'node:test';
import assert from 'node:assert/strict';
import {RECORDING_PART_BYTES,recordingFileName,compareRecordings} from '../src/recordingParts.js';
test('part ceiling uses decimal 1.8 GB and exported names preserve lesson order',()=>{
 assert.equal(RECORDING_PART_BYTES,1_800_000_000);
 const part={created:200,sessionCreated:100,sessionId:'abcdef12-1234',part:2};
 assert.equal(recordingFileName(part),'lesson-100-abcdef12-part-002.webm');
 assert.equal(recordingFileName({created:90}),'lesson-90.webm');
 assert.deepEqual([{...part,part:3},{...part,part:1},part].sort(compareRecordings).map(row=>row.part),[1,2,3]);
});
