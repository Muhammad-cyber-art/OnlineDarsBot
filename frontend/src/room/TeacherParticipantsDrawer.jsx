import React, { useEffect, useMemo, useRef, useState } from 'react';
import Icon from '../ui/Icon';
import { EmptyState } from '../ui/Feedback';
import { initials } from '../roomPresentation';

const roleName = { teacher: 'O‘qituvchi', admin: 'Admin', student: 'Talaba' };

export default function TeacherParticipantsDrawer({
  detail,
  user,
  byIdentity,
  connected,
  busy,
  run,
  onAction,
  onMuteAll,
}) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const edgeStartX = useRef(null);
  const panelStartX = useRef(null);

  const managed = ['teacher', 'admin'].includes(detail.role);
  const students = useMemo(() => {
    const q = search.trim().toLocaleLowerCase();
    return (detail.members || [])
      .filter(member => member.id !== user.id && member.role !== 'teacher')
      .filter(member => !q || member.name.toLocaleLowerCase().includes(q))
      .sort((a, b) => {
        const aOnline = connected && byIdentity?.has(String(a.id)) ? 1 : 0;
        const bOnline = connected && byIdentity?.has(String(b.id)) ? 1 : 0;
        return bOnline - aOnline || a.name.localeCompare(b.name);
      });
  }, [detail.members, user.id, search, connected, byIdentity]);

  const activeCount = useMemo(() => {
    if (!connected || !byIdentity) return 0;
    return (detail.members || []).filter(m => m.id !== user.id && byIdentity.has(String(m.id))).length;
  }, [detail.members, user.id, connected, byIdentity]);

  const hasOpenMics = (detail.members || []).some(m => m.role === 'student' && m.can_mic);

  useEffect(() => {
    if (!open) return;
    const onKey = event => { if (event.key === 'Escape') setOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  if (!managed) return null;

  const onEdgeTouchStart = event => {
    edgeStartX.current = event.touches?.[0]?.clientX ?? null;
  };
  const onEdgeTouchMove = event => {
    if (edgeStartX.current === null) return;
    const x = event.touches?.[0]?.clientX ?? edgeStartX.current;
    if (edgeStartX.current - x > 36) {
      setOpen(true);
      edgeStartX.current = null;
    }
  };
  const onEdgeTouchEnd = () => { edgeStartX.current = null; };

  const onPanelTouchStart = event => {
    panelStartX.current = event.touches?.[0]?.clientX ?? null;
  };
  const onPanelTouchMove = event => {
    if (panelStartX.current === null) return;
    const x = event.touches?.[0]?.clientX ?? panelStartX.current;
    if (x - panelStartX.current > 56) {
      setOpen(false);
      panelStartX.current = null;
    }
  };
  const onPanelTouchEnd = () => { panelStartX.current = null; };

  return (
    <>
      {!open && (
        <div
          className="teacher-edge-swipe"
          onTouchStart={onEdgeTouchStart}
          onTouchMove={onEdgeTouchMove}
          onTouchEnd={onEdgeTouchEnd}
        >
          <button
            type="button"
            className="teacher-edge-handle"
            onClick={() => setOpen(true)}
            title="O‘quvchilarni boshqarish (o‘ngdan chapga suring)"
            aria-label="O‘quvchilarni boshqarish"
            aria-expanded={open}
          >
            <Icon name="back" size={16} />
            <Icon name="users" size={20} />
            {connected && activeCount > 0 && <span className="edge-count">{activeCount}</span>}
          </button>
        </div>
      )}

      {open && (
        <button
          type="button"
          className="teacher-drawer-backdrop"
          aria-label="O‘quvchilar panelini yopish"
          onClick={() => setOpen(false)}
        />
      )}

      <aside
        className={'teacher-participants-drawer' + (open ? ' is-open' : '')}
        aria-label="O‘quvchilar boshqaruvi"
        aria-hidden={!open}
        onTouchStart={onPanelTouchStart}
        onTouchMove={onPanelTouchMove}
        onTouchEnd={onPanelTouchEnd}
      >
        <div className="teacher-drawer-header">
          <div>
            <h2><Icon name="users" size={19} />O‘quvchilar <span className="count-badge">{students.length}</span></h2>
            <small>{connected ? `${activeCount} faol onlayn` : 'Darsga ulanmagan'}</small>
          </div>
          <div className="teacher-drawer-head-actions">
            {!detail.ended && (
              <button
                type="button"
                className="member-icon-btn is-danger"
                disabled={busy || !hasOpenMics}
                title="Barcha talabalar mikrofonini yopish"
                aria-label="Barcha talabalar mikrofonini yopish"
                onClick={() => run(onMuteAll)}
              >
                <Icon name="micOff" size={20} />
              </button>
            )}
            <button
              type="button"
              className="icon-button"
              title="Yopish"
              aria-label="O‘quvchilar panelini yopish"
              onClick={() => setOpen(false)}
            >
              <Icon name="x" size={20} />
            </button>
          </div>
        </div>

        <label className="participant-search">
          <Icon name="search" size={17} />
          <span className="sr-only">O‘quvchini qidirish</span>
          <input
            type="search"
            value={search}
            onChange={event => setSearch(event.target.value)}
            placeholder="Ism bo‘yicha qidirish"
          />
          {search && (
            <button type="button" className="icon-button" aria-label="Qidiruvni tozalash" onClick={() => setSearch('')}>
              <Icon name="x" size={15} />
            </button>
          )}
        </label>

        <div className="teacher-drawer-list">
          {!students.length ? (
            <EmptyState icon="users" title={search ? 'O‘quvchi topilmadi' : 'Hali o‘quvchilar yo‘q'}>
              {search ? 'Boshqa ism bilan qidirib ko‘ring.' : 'Taklif havolasi bilan o‘quvchilar qo‘shilishi mumkin.'}
            </EmptyState>
          ) : students.map(member => {
            const live = connected ? byIdentity?.get(String(member.id)) : null;
            const online = Boolean(live);
            const canManageTarget = !detail.ended && (detail.role === 'teacher' || member.role !== 'admin');
            return (
              <div className={'teacher-student-row' + (online ? ' is-online' : '')} key={member.id}>
                <div className="teacher-student-meta">
                  <span className={'participant-avatar avatar-' + member.role + (live?.isSpeaking ? ' speaking-ring' : '')}>
                    {initials(member.name)}
                    <i className={'presence-dot' + (online ? ' online' : '')} />
                  </span>
                  <div className="participant-info">
                    <strong>
                      {member.name}
                      {member.role === 'admin' && <span className="role-chip admin-chip">Admin</span>}
                    </strong>
                    <span className={'participant-status ' + (online ? 'status-active' : 'status-muted')}>
                      {live?.isSpeaking ? 'Gapiryapti' : online ? 'Onlayn' : roleName[member.role] + ' · Oflayn'}
                    </span>
                  </div>
                </div>

                {canManageTarget && (
                  <div className="teacher-student-actions">
                    <button
                      type="button"
                      className={'member-icon-btn ' + (member.can_mic ? 'is-on' : 'is-off')}
                      disabled={busy}
                      title={member.can_mic ? 'Mikrofon ruxsatini olish' : 'Mikrofon berish'}
                      aria-label={`${member.name}: ${member.can_mic ? 'Mikrofon ruxsatini olish' : 'Mikrofon berish'}`}
                      aria-pressed={member.can_mic}
                      onClick={() => run(() => onAction(member, member.can_mic ? 'mute' : 'grant_mic'))}
                    >
                      <Icon name={member.can_mic ? 'mic' : 'micOff'} size={20} />
                    </button>

                    <button
                      type="button"
                      className={'member-icon-btn ' + (member.can_screen ? 'is-on' : 'is-off')}
                      disabled={busy}
                      title={member.can_screen ? 'Ekran ruxsatini olish' : 'Ekran berish'}
                      aria-label={`${member.name}: ${member.can_screen ? 'Ekran ruxsatini olish' : 'Ekran berish'}`}
                      aria-pressed={member.can_screen}
                      onClick={() => run(() => onAction(member, member.can_screen ? 'revoke_screen' : 'grant_screen'))}
                    >
                      <Icon name={member.can_screen ? 'monitor' : 'monitorOff'} size={20} />
                    </button>

                    {detail.role === 'teacher' && member.role === 'admin' && (
                      <button
                        type="button"
                        className={'member-icon-btn ' + (member.can_camera ? 'is-on' : 'is-off')}
                        disabled={busy}
                        title={member.can_camera ? 'Kamera ruxsatini olish' : 'Kamera berish'}
                        aria-label={`${member.name}: ${member.can_camera ? 'Kamera ruxsatini olish' : 'Kamera berish'}`}
                        aria-pressed={member.can_camera}
                        onClick={() => run(() => onAction(member, member.can_camera ? 'revoke_camera' : 'grant_camera'))}
                      >
                        <Icon name={member.can_camera ? 'camera' : 'cameraOff'} size={20} />
                      </button>
                    )}

                    {detail.role === 'teacher' && (
                      <button
                        type="button"
                        className={'member-icon-btn ' + (member.role === 'admin' ? 'is-admin' : 'is-off')}
                        disabled={busy}
                        title={member.role === 'admin' ? 'Adminlikni olish' : 'Admin qilish'}
                        aria-label={`${member.name}: ${member.role === 'admin' ? 'Adminlikni olish' : 'Admin qilish'}`}
                        aria-pressed={member.role === 'admin'}
                        onClick={() => run(() => onAction(member, member.role === 'admin' ? 'demote' : 'promote'))}
                      >
                        <Icon name={member.role === 'admin' ? 'shieldOff' : 'shield'} size={20} />
                      </button>
                    )}

                    <button
                      type="button"
                      className="member-icon-btn is-danger"
                      disabled={busy}
                      title="Xonadan chiqarish"
                      aria-label={`${member.name}: chiqarish`}
                      onClick={() => run(() => onAction(member, 'kick'))}
                    >
                      <Icon name="userMinus" size={20} />
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </aside>
    </>
  );
}
