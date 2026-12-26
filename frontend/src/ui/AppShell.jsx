import React, { useEffect, useState } from 'react';
import Icon from './Icon';

export default function AppShell({ user, busy, inRoom, view, onView, onBackToRooms, onLogout, children }) {
  const [menu, setMenu] = useState(false);
  const navigate = value => { onView(value); setMenu(false); };
  const goHome = () => {
    setMenu(false);
    if (inRoom && onBackToRooms) onBackToRooms();
    else navigate('rooms');
  };
  useEffect(() => {
    if (!menu) return;
    const onKey = event => { if (event.key === 'Escape') setMenu(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menu]);
  const headerTitle = view === 'groups' ? 'Telegram guruhlar' : inRoom ? 'Dars xonasi' : view === 'recordings' ? 'Yozuvlarim' : 'Mening darslarim';
  return (
    <div className={'app-shell' + (inRoom ? ' in-room' : '')}>
      <a href="#main-content" className="skip-link">Asosiy qismga o‘tish</a>
      <aside className={'sidebar' + (menu ? ' sidebar-open' : '')} aria-label="Asosiy navigatsiya">
        <a className="brand" href="/" onClick={event => { event.preventDefault(); if (!busy) goHome(); }}>
          <span className="brand-symbol"><Icon name="book" size={20} /></span>
          <span>online<span className="brand-accent">dars</span></span>
        </a>
        <nav className="sidebar-nav">
          {inRoom && (
            <button disabled={busy} onClick={goHome}>
              <Icon name="back" size={18} />Mening darslarim
            </button>
          )}
          <button disabled={busy} className={view === 'rooms' ? 'nav-active' : ''} onClick={() => navigate('rooms')}>
            <Icon name="grid" size={18} />{inRoom ? 'Jonli xona' : 'Mening darslarim'}
            <Icon name="chevron" size={14} />
          </button>
          <button disabled={busy || !user} className={view === 'recordings' ? 'nav-active' : ''} onClick={() => navigate('recordings')}>
            <Icon name="folder" size={18} />{inRoom ? 'Dars yozuvlari' : 'Yozuvlarim'}
          </button>
          {user?.is_teacher && (
            <button disabled={busy} className={view === 'groups' ? 'nav-active' : ''} onClick={() => navigate('groups')}>
              <Icon name="users" size={18} />Telegram guruhlar
            </button>
          )}
        </nav>
        <div className="sidebar-foot">
          <Icon name="shield" size={15} />
          <span>Himoyalangan jonli darslar</span>
        </div>
      </aside>
      {menu && <button className="sidebar-backdrop" aria-label="Menyuni yopish" onClick={() => setMenu(false)} />}
      <div className="workspace">
        <header className="app-header">
          <div className="header-location">
            <button className="icon-button mobile-menu" title="Menyuni ochish" aria-label="Menyuni ochish" aria-expanded={menu} onClick={() => setMenu(!menu)}>
              <Icon name="menu" size={20} />
            </button>
            <span className="header-wordmark">online<span>dars</span></span>
            <span className="desktop-label">Ish maydoni</span>
            <Icon name="chevron" size={14} />
            <strong>{headerTitle}</strong>
          </div>
          <div className="account">
            <span className="account-avatar" aria-hidden="true">{(user?.name || 'M').slice(0, 1).toLocaleUpperCase()}</span>
            <div>
              <strong>{user?.name || 'Mehmon'}</strong>
              <small>{user ? (user.is_teacher ? 'O‘qituvchi' : 'Ishtirokchi') : 'Telegram orqali kirish'}</small>
            </div>
            {user && !inRoom && (
              <button className="icon-button" disabled={busy} onClick={onLogout} title="Hisobdan chiqish" aria-label="Hisobdan chiqish">
                <Icon name="exit" size={18} />
              </button>
            )}
          </div>
        </header>
        {children}
      </div>
    </div>
  );
}
