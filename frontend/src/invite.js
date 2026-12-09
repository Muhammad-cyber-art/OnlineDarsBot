export function parseInviteInput(value,enteredKey=''){
 const text=value.trim();
 const link=text.match(/https?:\/\/(?:www\.)?t\.me\/[A-Za-z0-9_]+\?[^\s<>]+/i);
 let payload=text;
 if(link){
  try{payload=new URL(link[0].replace(/[.,;)`]+$/,'')).searchParams.get('start')||'';}
  catch{throw new Error('Taklif havolasi noto‘g‘ri.');}
 }
 const embedded=text.match(/AccessKey\s*[:=]\s*([A-Za-z0-9_-]{1,128})/i)?.[1]||'';
 const key=enteredKey.trim()||embedded;
 if(/^join_[A-Za-z0-9_-]{1,59}$/.test(payload))return {payload,key};
 if(/^[A-Za-z0-9_-]{1,40}$/.test(payload))return {token:payload,key};
 throw new Error('Taklif havolasini yoki butun taklif xabarini joylang.');
}
