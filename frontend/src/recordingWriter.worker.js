import {DiskWriter} from './diskWriter.js';
const disk=new DiskWriter();
self.onmessage=async({data})=>{
 try{
  if(data.operation==='open')await disk.open(navigator.storage,data.recordingId);
  else if(data.operation==='append')disk.append(data.buffer);
  else if(data.operation==='close')disk.close();
  self.postMessage({id:data.id,ok:true});
 }catch(error){
  try{disk.close();}catch{}
  self.postMessage({id:data.id,ok:false,name:error.name,message:error.message});
 }
};
