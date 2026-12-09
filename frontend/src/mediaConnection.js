/** One explicit connection intent at a time; UI rerenders never reconnect the room. */
export class MediaConnection {
 constructor(room,onError=()=>{}){
  this.room=room;this.onError=onError;this.queue=Promise.resolve();
  this.target=null;this.version=0;this.transitioning=false;this.disposed=false;
 }
 set(value){
  const target=value?value.url+'\0'+value.token:null;
  if(this.disposed||target===this.target)return this.queue;
  this.target=target;const version=++this.version;
  this.queue=this.queue.then(async()=>{
   if(this.disposed||version!==this.version)return;
   this.transitioning=true;
   try{
    if(this.room.state!=='disconnected')await this.room.disconnect();
    if(this.disposed||version!==this.version)return;
    if(value){
     await this.room.connect(value.url,value.token);
     if(this.disposed||version!==this.version)await this.room.disconnect();
    }
   }catch(error){
    if(!this.disposed&&version===this.version)this.onError(error);
   }finally{this.transitioning=false;}
  });
  return this.queue;
 }
 dispose(){
  if(this.disposed)return this.queue;
  this.disposed=true;this.target=null;++this.version;
  // Abort an in-flight SDK connect, then let its queue finish before final cleanup.
  const abort=Promise.resolve().then(()=>this.room.disconnect()).catch(()=>{});
  this.queue=Promise.all([this.queue,abort]).then(()=>this.room.disconnect()).catch(()=>{});
  return this.queue;
 }
}
export function disconnectMessage(reason){
 if(reason===2)return 'Bu Telegram hisobi shu darsga boshqa oynadan kirdi. Har bir qatnashchi alohida hisob bilan kirsin.';
 if(reason===4)return 'Siz darsdan chiqarildingiz yoki kirish ruxsatingiz olindi.';
 if(reason===5)return 'Dars xonasi yopildi.';
 if(reason===1)return '';
 return 'Jonli ulanish uzildi. Qayta ulanish tugmasi orqali yangi ulanish boshlashingiz mumkin.';
}
