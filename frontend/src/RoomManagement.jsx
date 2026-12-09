import React,{useEffect,useState} from 'react';
export const roleName={teacher:'O‘qituvchi',admin:'Administrator',student:'Talaba'};
export function MemberPanel({detail,user,busy,run,onAction,onMuteAll}){
 const [search,setSearch]=useState(''),[role,setRole]=useState('all');
 const managed=['teacher','admin'].includes(detail.role);
 const visible=detail.members.filter(member=>(role==='all'||member.role===role)&&member.name.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
 const removed=detail.removed_members||[];
 const hasOpenMics=detail.members.some(member=>member.role==='student'&&member.can_mic);
 return <aside className="card members"><h2>A’zolar <small>{detail.members.length}</small></h2>
  <label className="member-search">A’zoni topish<input type="search" placeholder="Ism bilan qidirish" value={search} onChange={event=>setSearch(event.target.value)}/></label>
  <div className="role-filters" aria-label="Rol bo‘yicha saralash">{[['all','Barchasi'],['student','Talabalar'],['admin','Adminlar']].map(([value,label])=><button key={value} className={role===value?'filter-active':'secondary'} onClick={()=>setRole(value)}>{label}</button>)}</div>
  {managed&&!detail.ended&&<button className="secondary mute-all" disabled={busy||!hasOpenMics} onClick={()=>run(onMuteAll)}>Talabalar mikrofonini yopish</button>}
  {!visible.length&&<p className="selection-hint">Mos a’zo topilmadi.</p>}
  {visible.map(member=><div className="member" key={member.id}>
   <div><b>{member.name}{member.id===user.id?' (siz)':''}</b><small>{roleName[member.role]} · {member.can_mic?'Mikrofon ruxsati bor':'Tinglovchi'}{member.can_screen?' · Ekran ruxsati bor':''}</small></div>
   {managed&&!detail.ended&&member.id!==user.id&&member.role!=='teacher'&&<div className="member-actions">
    <button disabled={busy} onClick={()=>run(()=>onAction(member,member.can_mic?'mute':'grant_mic'))}>{member.can_mic?'Ovoz ruxsatini olish':'Mikrofon berish'}</button>
    <button disabled={busy} onClick={()=>run(()=>onAction(member,member.can_screen?'revoke_screen':'grant_screen'))}>{member.can_screen?'Ekran ruxsatini olish':'Ekran berish'}</button>
    {detail.role==='teacher'&&member.role==='admin'&&<button disabled={busy} onClick={()=>run(()=>onAction(member,member.can_camera?'revoke_camera':'grant_camera'))}>{member.can_camera?'Kamera ruxsatini olish':'Kamera berish'}</button>}
    {detail.role==='teacher'&&<button disabled={busy} onClick={()=>run(()=>onAction(member,member.role==='admin'?'demote':'promote'))}>{member.role==='admin'?'Adminni olish':'Admin qilish'}</button>}
    <button disabled={busy} className="danger" onClick={()=>run(()=>onAction(member,'kick'))}>Chiqarish</button>
   </div>}
  </div>)}
  {managed&&removed.length>0&&<details className="removed-members"><summary>Chiqarilgan a’zolar ({removed.length})</summary>{removed.map(member=><div className="member" key={member.id}><b>{member.name}</b><small>{roleName[member.role]}</small>{!detail.ended&&<button disabled={busy} className="secondary" onClick={()=>run(()=>onAction(member,'restore'))}>Qayta ruxsat berish</button>}</div>)}</details>}
 </aside>;
}

export function RoomSettings({detail,busy,run,onInvite,onRevokeInvite,onAdmin,onSelection,notice}){
 const [requireKey,setRequireKey]=useState(true),[invite,setInvite]=useState(detail.invite||null),[search,setSearch]=useState(''),[hours,setHours]=useState(24);
 useEffect(()=>{setInvite(previous=>previous?.token===detail.invite?.token?previous:(detail.invite||null));},[detail.invite?.token]);
 if(!['teacher','admin'].includes(detail.role))return null;
 const choices=detail.members.filter(member=>member.role!=='teacher'&&member.name.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
 const selection=detail.selection;
 async function copy(){
  if(!navigator.clipboard)throw new Error('Nusxalash qo‘llanmaydi. Havola va kalitni belgilang.');
  await navigator.clipboard.writeText(detail.title+'\n'+invite.deep_link);
  notice('Taklif nusxalandi.');
 }
 function status(kind){
  if(selection?.kind!==kind)return null;
  if(selection.status==='completed')return <p className="selection-result" role="status">{selection.result?.message} {selection.result?.name||selection.result?.title||''}</p>;
  if(selection.status==='pending')return <p className="selection-hint">Tanlov Telegram’da davom etmoqda. Quyidagi tugmadan qayta boshlashingiz mumkin.</p>;
  if(selection.status==='cancelled')return <p className="selection-hint">Tanlov bekor qilingan. Qaytadan tanlashingiz mumkin.</p>;
  return null;
 }
 return <div className="columns room-settings">
  <section className="card"><h2>Darsga taklif</h2>
   {detail.ended?<p>Dars tugagan. Yangi taklif yaratish yopilgan.</p>:<>
    {invite&&<div className="invite-result"><label>Taklif havolasi<input readOnly value={invite.deep_link} onFocus={event=>event.target.select()}/></label>
     <small>Yangi qatnashchilar uchun amal qiladi: {new Date(invite.expires_at).toLocaleString()}</small>
     <div className="controls"><a className="button" href={'https://t.me/share/url?'+new URLSearchParams({url:invite.deep_link,text:detail.title+' — darsga qo‘shiling'})} target="_blank" rel="noreferrer">Telegram’da taklif yuborish</a>
     <button disabled={busy} className="secondary" onClick={()=>run(copy)}>Taklifni nusxalash</button></div>
     <p className="selection-hint">Bu havola kirish ruxsatini beradi. Uni faqat dars qatnashchilariga yuboring.</p>
     <details className="manual-entry"><summary>Link va AccessKey bilan qo‘lda kirish</summary>
      <label>Oddiy havola<input readOnly value={invite.manual_link} onFocus={event=>event.target.select()}/></label>
      {invite.key?<label>Zaxira AccessKey<input readOnly value={invite.key} onFocus={event=>event.target.select()}/></label>:<p>{invite.key_required?'AccessKey faqat yaratilgan paytda ko‘rsatiladi. Yuqoridagi tayyor taklifni ulashish uchun uni bilish shart emas.':'Bu oddiy havola uchun ham AccessKey talab qilinmaydi.'}</p>}
     </details>
     <button disabled={busy} className="danger" onClick={()=>run(async()=>{await onRevokeInvite();setInvite(null);})}>Taklifni yopish</button>
    </div>}
    <details className="manual-entry" open={!invite}><summary>{invite?'Taklifni yangilash va sozlamalar':'Taklif yaratish'}</summary>
     <label>Amal qilish muddati<select value={hours} onChange={event=>setHours(Number(event.target.value))}><option value={1}>1 soat</option><option value={24}>24 soat</option><option value={168}>7 kun</option></select></label>
     <label className="checkbox-label"><input type="checkbox" checked={requireKey} onChange={event=>setRequireKey(event.target.checked)}/>Qo‘lda kirish uchun zaxira AccessKey yaratish</label>
     <button disabled={busy} className={invite?'secondary':''} onClick={()=>run(async()=>{setInvite(await onInvite(requireKey,hours));notice('Tayyor taklif yaratildi. Qabul qiluvchi kalit yozishi shart emas.');})}>{invite?'Havolani yangilash':'Tayyor taklif yaratish'}</button>
     {invite&&<p className="selection-hint">Yangilash oldingi taklif bilan yangi odamlar kirishini to‘xtatadi. Oldin qo‘shilgan a’zolar darsni ochishda davom etadi.</p>}
    </details>
   </>}
  </section>
  <section className="card group-card"><h2>Dars guruhi</h2>
   {detail.group_linked?<div className="linked-group"><span className="picker-avatar" aria-hidden="true">G</span><div><strong>{detail.telegram_chat_title||'Bog‘langan guruh'}</strong></div><span className="linked-badge">Bog‘langan</span></div>:null}
   {status('group')}
   <button disabled={busy} className="telegram-pick" onClick={()=>run(()=>onSelection('group'))}>{detail.group_linked?'Telegram’da guruhni almashtirish':'Telegram’dan guruh tanlash'}</button>
  </section>
  {detail.role==='teacher'&&!detail.ended&&<section className="card admin-card"><h2>Administrator tayinlash</h2>
   <label className="search-label">Xona a’zolari<input type="search" placeholder="Ism bo‘yicha qidirish" value={search} onChange={event=>setSearch(event.target.value)}/></label>
   <div className="member-picker-list">{choices.length?choices.map(member=><div className="member-choice" key={member.id}>
    <span className="picker-avatar" aria-hidden="true">{member.name.slice(0,1).toLocaleUpperCase()}</span><span className="member-choice-name"><strong>{member.name}</strong><small>{roleName[member.role]}</small></span>
    {member.role==='admin'?<span className="linked-badge">Administrator</span>:<button disabled={busy} className="secondary" onClick={()=>run(()=>onAdmin(member.telegram_id))}>Admin qilish</button>}
   </div>):<p className="selection-hint">{search?'Bunday ismli a’zo topilmadi.':'Boshqa a’zo hali yo‘q. Telegram’dan foydalanuvchi tanlang.'}</p>}</div>
   {status('admin')}
   <button disabled={busy} className="telegram-pick" onClick={()=>run(()=>onSelection('admin'))}>Telegram’dan foydalanuvchi tanlash</button>
  </section>}
 </div>;
}
