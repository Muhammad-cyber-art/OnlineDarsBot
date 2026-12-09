// Runs inside a dedicated worker: append and flush one durable OPFS file.
export class DiskWriter {
 async open(storage,id){
  const root=await storage.getDirectory();
  this.directory=await root.getDirectoryHandle('lesson-recordings',{create:true});
  const file=await this.directory.getFileHandle(id+'.webm',{create:true});
  this.handle=await file.createSyncAccessHandle();this.offset=this.handle.getSize();
  if(this.offset!==0){this.handle.close();throw new Error('Recording file already exists');}
 }
 append(buffer){
  const bytes=new Uint8Array(buffer);let written=0;
  while(written<bytes.length){
   const count=this.handle.write(bytes.subarray(written),{at:this.offset});
   if(count<=0)throw new Error('Disk write made no progress');
   written+=count;this.offset+=count;
  }
  this.handle.flush();return this.offset;
 }
 close(){if(this.handle){try{this.handle.flush();}finally{this.handle.close();this.handle=null;}}}
}
