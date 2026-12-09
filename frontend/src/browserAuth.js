export const BROWSER_LOGIN_KEY='telegram-browser-login';
export function readBrowserLogin(storage,now=Date.now()){
 try{
  const value=JSON.parse(storage.getItem(BROWSER_LOGIN_KEY)||'null');
  if(!value)return null;
  const expires=Date.parse(value.expires_at);
  const url=new URL(value.deep_link);
  if(!/^[A-Za-z0-9_-]{32}$/.test(value.id)||!/^[A-Za-z0-9_-]{43}$/.test(value.verifier)||
     !/^\d{6}$/.test(value.display_code)||!Number.isFinite(expires)||expires<=now||expires-now>185000||
     url.origin!=='https://t.me'||url.username||url.password||url.hash||url.search!=='?start=login_'+value.id||!/^\/[A-Za-z0-9_]+$/.test(url.pathname)||url.searchParams.get('start')!=='login_'+value.id)throw new Error('invalid');
  return value;
 }catch{storage.removeItem(BROWSER_LOGIN_KEY);return null;}
}
