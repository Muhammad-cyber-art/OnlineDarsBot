export function createHandTracker(){
 let initialized=false,known=new Set();
 return {
  reset(){initialized=false;known=new Set();},
  update(state,selfUserId){
   if(!state){return [];}
   const queue=Array.isArray(state.queue)?state.queue:[];
   const next=new Set(queue.map(person=>person.user_id));
   if(state.ended||!state.can_manage){
    known=next;
    initialized=true;
    return [];
   }
   if(!initialized){
    known=next;
    initialized=true;
    return [];
   }
   const added=queue.filter(person=>person.user_id!==selfUserId&&!known.has(person.user_id));
   known=next;
   return added;
  }
 };
}

export function notificationPermission(scope=globalThis){
 if(!scope.Notification)return 'unsupported';
 return scope.Notification.permission||'default';
}

export async function requestNotificationPermission(scope=globalThis){
 if(!scope.Notification?.requestPermission)return 'unsupported';
 try{return await scope.Notification.requestPermission();}catch{return notificationPermission(scope);}
}

export function sendBrowserHandNotification(person,{roomId,roomTitle,onOpen,scope=globalThis}={}){
 if(!scope.Notification||scope.Notification.permission!=='granted')return null;
 try{
  const item=new scope.Notification(roomTitle||'Dars xonasi',{
   body:`${person.name} qo‘l ko‘tardi`,
   tag:`hand-${roomId}-${person.user_id}`,
   renotify:true,
   requireInteraction:false,
   icon:'/assets/favicon.svg'
  });
  item.onclick=()=>{
   try{scope.focus?.();}catch{}
   onOpen?.();
   item.close?.();
  };
  return item;
 }catch{return null;}
}
