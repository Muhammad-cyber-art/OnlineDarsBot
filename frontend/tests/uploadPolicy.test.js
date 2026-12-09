import test from 'node:test';
import assert from 'node:assert/strict';
import {MAX_FILE_BYTES,recordingDeliveryProblem} from '../src/uploadPolicy.js';
test('large single recordings remain local and are rejected before constructing upload bodies',()=>{
 assert.match(recordingDeliveryProblem({size:MAX_FILE_BYTES+1,state:'ready'}),/bitta faylda/);
 assert.equal(recordingDeliveryProblem({size:MAX_FILE_BYTES,state:'ready'}),'');
 assert.match(recordingDeliveryProblem({size:1,state:'interrupted'}),/yakunlanmagan/);
 assert.match(recordingDeliveryProblem({size:1,active:true}),/to‘xtatib/);
});
