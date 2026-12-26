import React, { useMemo, useState } from 'react';
import Icon from './ui/Icon';
import { ConfirmationModal, EmptyState, LoadingSkeleton } from './ui/Feedback';
import TelegramLogin from './TelegramLogin';
import RecordingLibrary from './FileSharing';
import GroupsPanel from './GroupsPanel';
import { api } from './api';
import { parseInviteInput } from './invite';

export default function Dashboard({ user, rooms, busy, bootReady, view, run, accept, refresh, enter, notice, onError, error }) {
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [title, setTitle] = useState('');
  const [join, setJoin] = useState('');
  const [key, setKey] = useState('');
  const [login, setLogin] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const activeCount = useMemo(() => rooms.filter(room => !room.ended).length, [rooms]);
  const endedCount = rooms.length - activeCount;
  const filtered = useMemo(
    () => rooms.filter(room => (filter === 'all' || (filter === 'active' ? !room.ended : room.ended)) && room.title.toLocaleLowerCase().includes(query.toLocaleLowerCase())),
    [rooms, filter, query],
  );
  const complete = auth => {
    accept(auth);
    return run(async () => {
      await refresh();
      const roomId = new URLSearchParams(location.search).get('room');
      if (roomId) await enter(roomId);
    });
  };

  if (!bootReady) return <main id="main-content" className="dashboard"><LoadingSkeleton /></main>;

  if (!user) {
    return (
      <main id="main-content" className="welcome-page">
        <section className="card login-card">
          <span className="login-emblem"><Icon name="book" size={26} /></span>
          <h2>Online Darsga kirish</h2>
          <p className="login-subtitle">Jonli darslar, ekran ulashish va yozuvlar — bir joyda.</p>
          <ol className="onboarding-steps" aria-label="Kirish tartibi">
            <li><span className="step-num">1</span><span>Telegram botda kirish so‘rovini oching</span></li>
            <li><span className="step-num">2</span><span>6 xonali kodni tasdiqlang</span></li>
            <li><span className="step-num">3</span><span>Dars xonasiga avtomatik kiring</span></li>
          </ol>
          <TelegramLogin disabled={busy} onAuthenticated={complete} />
          <div className="login-divider"><span />yoki<span /></div>
          <details className="manual-entry">
            <summary>Bir martalik kod bilan kirish</summary>
            <form onSubmit={event => {
              event.preventDefault();
              run(async () => { accept(await api('/auth/desktop', 'POST', { code: login })); await refresh(); });
            }}>
              <label>Kirish kodi
                <input required value={login} onChange={event => setLogin(event.target.value)} autoComplete="off" placeholder="Botdan olingan kod" />
              </label>
              <button disabled={busy}>Kirish<Icon name="arrow" size={16} /></button>
            </form>
          </details>
        </section>
      </main>
    );
  }

  if (view === 'recordings') {
    return (
      <main id="main-content" className="dashboard">
        <div className="page-heading">
          <div>
            <h1>Yozuvlarim<span className="heading-dot">.</span></h1>
            <p>Qurilmangizda saqlangan dars audio va videolari</p>
          </div>
        </div>
        <RecordingLibrary run={run} busy={busy} notice={notice} onError={onError} />
      </main>
    );
  }

  if (view === 'groups' && user.is_teacher) {
    return <GroupsPanel busy={busy} run={run} error={error} notice={notice} onRefreshRooms={refresh} />;
  }

  return (
    <main id="main-content" className="dashboard">
      <div className="page-heading">
        <div>
          <h1>Mening darslarim<span className="heading-dot">.</span></h1>
          <p>{user.is_teacher ? 'Dars yarating, taklif ulashing va jonli darsni boshqaring.' : 'Ochiq darsga kiring yoki taklif havolasidan foydalaning.'}</p>
        </div>
        {user.is_teacher && (
          <button disabled={busy} onClick={() => setCreateOpen(value => !value)}>
            <Icon name={createOpen ? 'x' : 'plus'} size={17} />{createOpen ? 'Yopish' : 'Yangi dars'}
          </button>
        )}
      </div>

      {rooms.length > 0 && (
        <div className="dashboard-stats" aria-label="Darslar statistikasi">
          <div className="stat-tile">
            <span className="stat-tile-icon"><Icon name="headphones" size={18} /></span>
            <div><strong>{activeCount}</strong><small>Ochiq darslar</small></div>
          </div>
          <div className="stat-tile">
            <span className="stat-tile-icon is-muted"><Icon name="folder" size={18} /></span>
            <div><strong>{endedCount}</strong><small>Yakunlangan</small></div>
          </div>
        </div>
      )}

      {createOpen && user.is_teacher && (
        <section className="card create-room">
          <div className="section-heading">
            <h2><Icon name="plus" size={18} />Yangi dars yaratish</h2>
            <button className="icon-button" aria-label="Yaratish formasini yopish" onClick={() => setCreateOpen(false)}><Icon name="x" size={18} /></button>
          </div>
          <form onSubmit={event => {
            event.preventDefault();
            run(async () => {
              const room = await api('/rooms', 'POST', { title });
              setTitle('');
              setCreateOpen(false);
              await refresh();
              await enter(room.id);
              notice('Xona yaratildi. Endi taklif ulashishingiz mumkin.');
            });
          }}>
            <label>Dars nomi
              <input autoFocus required maxLength={160} value={title} onChange={event => setTitle(event.target.value)} placeholder="Masalan: Ingliz tili — suhbat darsi" />
            </label>
            <button disabled={busy || !title.trim()}>Xona yaratish<Icon name="arrow" size={16} /></button>
          </form>
        </section>
      )}

      <div className="dashboard-grid">
        <section className="lesson-library">
          <div className="section-heading">
            <h2>Dars xonalari <span className="count-badge">{rooms.length}</span></h2>
            <button className="text-button" disabled={busy} onClick={() => run(refresh)}>
              <Icon name="refresh" size={15} />Yangilash
            </button>
          </div>
          <div className="library-toolbar">
            <div className="segmented-control" role="group" aria-label="Darslarni saralash">
              {[['all', 'Barchasi'], ['active', 'Ochiq'], ['ended', 'Yakunlangan']].map(([value, label]) => (
                <button key={value} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>
              ))}
            </div>
            <label className="library-search">
              <Icon name="search" size={16} />
              <span className="sr-only">Dars nomini qidirish</span>
              <input type="search" placeholder="Darsni qidirish…" value={query} onChange={event => setQuery(event.target.value)} />
            </label>
          </div>
          <div className="room-cards">
            {filtered.map(room => (
              <div className={'room-card-item' + (room.is_owner ? ' has-delete' : '')} key={room.id}>
                <button className={'room-card' + (room.ended ? ' room-ended' : '')} disabled={busy} onClick={() => run(() => enter(room.id))}>
                  <span className="room-card-top">
                    <span className="room-card-icon"><Icon name={room.ended ? 'folder' : 'headphones'} size={20} /></span>
                    <span className={'subtle-badge' + (!room.ended ? ' badge-active' : '')}>
                      {!room.ended && <span className="live-dot" />}
                      {room.ended ? 'Yakunlangan' : 'Ochiq xona'}
                    </span>
                  </span>
                  <h3>{room.title}</h3>
                  <span className="room-card-bottom">
                    {room.ended ? 'Materiallarni ochish' : 'Darsga kirish'}
                    <Icon name="arrow" size={16} />
                  </span>
                </button>
                {room.is_owner && (
                  <button
                    type="button"
                    className="icon-button room-delete-btn"
                    title="Xonani o‘chirish"
                    aria-label={room.title + ' xonasini o‘chirish'}
                    disabled={busy}
                    onClick={() => setDeleteTarget(room)}
                  >
                    <Icon name="trash" size={15} />
                  </button>
                )}
              </div>
            ))}
          </div>
          {!filtered.length && (
            <div className="card">
              <EmptyState
                icon={query ? 'search' : 'book'}
                title={query ? 'Dars topilmadi' : (!rooms.length && !user.is_teacher ? "Hozircha sizda darslar yo'q" : 'Hali darslar yo‘q')}
                action={user.is_teacher && !query && !createOpen ? (
                  <button onClick={() => setCreateOpen(true)}><Icon name="plus" size={16} />Birinchi darsni yaratish</button>
                ) : null}
              >
                {query
                  ? 'Boshqa nom bilan qidirib ko‘ring.'
                  : (!rooms.length && !user.is_teacher
                    ? "Darslarga yozilish uchun ro'yxatdan o'ting: @Jamshid_Ozodboyevich, tel: 99 775 10 13"
                    : 'Taklif havolasi bilan qo‘shiling yoki yangi dars yarating.')}
              </EmptyState>
            </div>
          )}
        </section>

        <aside className="dashboard-aside">
          <section className="card join-card">
            <div className="join-card-head">
              <span className="join-icon"><Icon name="link" size={18} /></span>
              <div>
                <h2>Taklif bormi?</h2>
                <small>Havolani joylang — darhol kiring</small>
              </div>
            </div>
            <form onSubmit={event => {
              event.preventDefault();
              run(async () => {
                const room = await api('/join', 'POST', parseInviteInput(join, key));
                setJoin('');
                setKey('');
                await refresh();
                await enter(room.id);
              });
            }}>
              <label>
                <span className="sr-only">Taklif havolasi</span>
                <textarea required rows={3} value={join} onChange={event => setJoin(event.target.value)} placeholder="https://t.me/... havolasini shu yerga joylang" />
              </label>
              <details className="manual-entry">
                <summary>AccessKey alohida berilganmi?</summary>
                <label>AccessKey
                  <input value={key} onChange={event => setKey(event.target.value)} autoComplete="off" />
                </label>
              </details>
              <button disabled={busy}>Darsga qo‘shilish<Icon name="arrow" size={16} /></button>
            </form>
          </section>
        </aside>
      </div>

      <ConfirmationModal
        open={Boolean(deleteTarget)}
        title="Xonani o‘chirasizmi?"
        icon="trash"
        cancelLabel="Bekor qilish"
        confirmLabel="Xonani o‘chirish"
        busy={busy}
        error={error}
        onCancel={() => { onError(''); setDeleteTarget(null); }}
        onConfirm={() => run(async () => {
          await api('/rooms/' + deleteTarget.id, 'DELETE');
          setDeleteTarget(null);
          await refresh();
          notice('Xona o‘chirildi.');
        })}
      >
        {deleteTarget ? `"${deleteTarget.title}" xonasi va undagi barcha xabarlar, takliflar hamda a’zoliklar butunlay o‘chiriladi.` : ''}
      </ConfirmationModal>
    </main>
  );
}
