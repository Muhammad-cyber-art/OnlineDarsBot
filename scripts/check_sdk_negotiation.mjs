// Execute the installed SDK negotiation code without browser capture or real users.
import {build} from '../frontend/node_modules/esbuild/lib/main.js';
import {fileURLToPath} from 'node:url';
import {dirname,join} from 'node:path';
import {execFileSync} from 'node:child_process';
const root=dirname(dirname(fileURLToPath(import.meta.url)));
const output=join(root,'.local/sdk-negotiation-probe.cjs');
await build({stdin:{resolveDir:root,sourcefile:'sdk-compatibility-probe.js',contents:`
import {PCTransportManager as Manager} from './frontend/node_modules/livekit-client/src/room/PCTransportManager.ts';
import {EventEmitter} from 'node:events';
async function probe(answerId){
 const manager=Object.create(Manager.prototype),publisher=new EventEmitter();
 publisher.latestOfferId=0;publisher.latestAcknowledgedOfferId=0;
 publisher.negotiate=async()=>{publisher.latestOfferId=7;queueMicrotask(()=>publisher.emit('offerAnswered',answerId));};
 manager.publisher=publisher;manager.peerConnectionTimeout=30;manager.log={debug(){}};
 try{await manager.negotiate(new AbortController());return 'resolved';}catch{return 'timed-out';}
}
(async()=>{
 const legacy=await probe(0),numbered=await probe(7);
 console.log('Installed SDK with legacy answer ID 0:',legacy);
 console.log('Installed SDK with matching answer ID 7:',numbered);
 if(legacy!=='timed-out'||numbered!=='resolved')throw new Error('Negotiation compatibility assumption changed');
 console.log('PASS: reproduced the old-server failure and verified the matching-ID path in installed SDK');
})().catch(()=>{process.exitCode=1;});
`},bundle:true,platform:'node',format:'cjs',outfile:output,logLevel:'silent'});
execFileSync(process.execPath,[output],{stdio:'inherit',cwd:root});
