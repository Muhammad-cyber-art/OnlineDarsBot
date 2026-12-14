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
