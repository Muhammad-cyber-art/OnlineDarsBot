import React,{useState} from 'react';
import Icon from './Icon';

export default function AppShell({user,busy,inRoom,view,onView,onBackToRooms,onLogout,children}){
 const [menu,setMenu]=useState(false);
 const navigate=value=>{onView(value);setMenu(false);};
 const goHome=()=>{setMenu(false);if(inRoom&&onBackToRooms)onBackToRooms();else navigate('rooms');};
 const headerTitle=view==='groups'?'Telegram guruhlar':inRoom?'Dars xonasi':view==='recordings'?'Yozuvlarim':'Mening darslarim';
 return <div className={'app-shell'+(inRoom?' in-room':'')}>
  <a href="#main-content" className="skip-link">Asosiy qismga o‘tish</a>
  <aside className={'sidebar'+(menu?' sidebar-open':'')} aria-label="Asosiy navigatsiya">
   <a className="brand" href="/" onClick={event=>{event.preventDefault();if(!busy)goHome();}}><span className="brand-symbol"><Icon name="book" size={25}/></span><span>online<span className="brand-accent">dars</span></span></a>
   <nav className="sidebar-nav">
    {inRoom&&<button disabled={busy} onClick={goHome}><Icon name="back"/>Mening darslarim</button>}
    <button disabled={busy} className={view==='rooms'?'nav-active':''} onClick={()=>navigate('rooms')}><Icon name="grid"/>{inRoom?'Jonli xona':'Mening darslarim'}<Icon name="chevron" size={15}/></button>
    <button disabled={busy||!user} className={view==='recordings'?'nav-active':''} onClick={()=>navigate('recordings')}><Icon name="folder"/>{inRoom?'Dars yozuvlari':'Yozuvlarim'}</button>
    {user?.is_teacher&&<button disabled={busy} className={view==='groups'?'nav-active':''} onClick={()=>navigate('groups')}><Icon name="users"/>Telegram guruhlar</button>}
   </nav>
  </aside>
  {menu&&<button className="sidebar-backdrop" aria-label="Menyuni yopish" onClick={()=>setMenu(false)}/>}
  <div className="workspace"><header className="app-header"><div className="header-location"><button className="icon-button mobile-menu" title="Menyuni ochish" aria-label="Menyuni ochish" onClick={()=>setMenu(!menu)}><Icon name="menu"/></button><span className="header-wordmark">online<span>dars</span></span><span className="desktop-label">Ish maydoni</span><Icon name="chevron" size={14}/><strong>{headerTitle}</strong></div><div className="account"><span className="account-avatar">{(user?.name||'M').slice(0,1).toLocaleUpperCase()}</span><div><strong>{user?.name||'Mehmon'}</strong><small>{user?(user.is_teacher?'O‘qituvchi':'Ishtirokchi'):'Telegram orqali kirish'}</small></div>{user&&!inRoom&&<button className="icon-button" disabled={busy} onClick={onLogout} title="Hisobdan chiqish" aria-label="Hisobdan chiqish"><Icon name="exit" size={18}/></button>}</div></header>
  {children}
  </div>
 </div>;
}
