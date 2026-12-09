let session = sessionStorage.getItem('session') || '';
export function setSession(value) {
  session=value;
  if(value) sessionStorage.setItem('session',value); else sessionStorage.removeItem('session');
}
export class ApiError extends Error {
  constructor(message,status,data){super(message);this.status=status;this.data=data;}
}
export async function api(path,method='GET',data) {
  method=method.toUpperCase();
  if(data===undefined&&['POST','PUT','PATCH'].includes(method))data={};
  const form=data instanceof FormData;
  const response=await fetch('/api'+path,{method,headers:{
    ...(session?{Authorization:'Bearer '+session}:{}),
    ...(!form&&data?{'Content-Type':'application/json'}:{})
  },body:data?(form?data:JSON.stringify(data)):undefined});
  const value=await response.json().catch(()=>({detail:'Server javobi olinmadi. Qayta urinib ko‘ring.'}));
  if(!response.ok) {
    const message=Array.isArray(value)?value.join(' '):(value.detail || Object.entries(value).map(([key,text])=>key+': '+text).join(' '));
    throw new ApiError(String(message),response.status,value);
  }
  return value;
}

export function uploadFile(path,data,onProgress){
 return new Promise((resolve,reject)=>{
  const request=new XMLHttpRequest();request.open('POST','/api'+path);
  if(session)request.setRequestHeader('Authorization','Bearer '+session);
  request.upload.onprogress=event=>{if(event.lengthComputable)onProgress?.({phase:'upload',percent:Math.round(event.loaded/event.total*100)});};
  request.upload.onload=()=>onProgress?.({phase:'delivery'});
  request.onload=()=>{
   let value;try{value=JSON.parse(request.responseText);}catch{value={detail:'Server javobi olinmadi.'};}
   if(request.status>=200&&request.status<300)resolve(value);
   else reject(new ApiError(value.detail||'Fayl yuborilmadi.',request.status,value));
  };
  request.onerror=()=>reject(new ApiError('Tarmoq uzildi. Yuborish holatini yangilang; qayta yuborishdan oldin natijani tekshiring.',0,{}));
  request.send(data);
 });
}
