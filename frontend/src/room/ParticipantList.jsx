import React,{memo,useMemo,useState,useRef,useEffect} from 'react';
import Icon from '../ui/Icon';
import {EmptyState} from '../ui/Feedback';
import {initials,filterParticipants,participantPresentation} from '../roomPresentation';

const ParticipantItem=memo(function ParticipantItem({member,present,speaking,micEnabled,connected,isMe,style,position,hasFloor}){
 const audio=participantPresentation(member,present?{isSpeaking:speaking,isMicrophoneEnabled:micEnabled}:null,connected);
 const state=audio.speaking?audio:position?{...audio,status:'Qo‘l ko‘tardi · '+position+'-navbat',tone:'raised',icon:'hand'}:hasFloor?{...audio,status:'So‘z berilgan'+(!audio.online?' · xonada emas':''),tone:'active',icon:'mic'}:audio;
 return <li className={'participant-row '+state.tone+(state.speaking?' is-speaking':'')} style={style}><span className={'participant-avatar avatar-'+member.role+(state.speaking?' speaking-ring':'')}>{initials(member.name)}<i className={'presence-dot'+(state.online?' online':'')}/></span><div className="participant-info"><strong>{member.name}{isMe&&<small>siz</small>}{member.role==='teacher'&&<span className="role-chip">O‘qituvchi</span>}{member.role==='admin'&&<span className="role-chip admin-chip">Admin</span>}</strong><span className={'participant-status status-'+state.tone}>{state.status}</span></div><span className={'participant-state status-'+state.tone} title={state.status}><Icon name={state.icon} size={20}/></span></li>;
});

export default function ParticipantList({members,user,byIdentity,connected,managed,onManage,queue=[],floorId}){
 const [search,setSearch]=useState(''),[scrollTop,setScrollTop]=useState(0);
 const scrollRef=useRef(null);
 useEffect(()=>{if(scrollRef.current)scrollRef.current.scrollTop=0;setScrollTop(0);},[search]);
 const filtered=useMemo(()=>filterParticipants(members,search),[members,search]);
 const positions=useMemo(()=>new Map(queue.map((person,index)=>[person.user_id,index+1])),[queue]);
 const virtual=filtered.length>80,rowHeight=84,start=virtual?Math.min(Math.max(0,filtered.length-13),Math.max(0,Math.floor(scrollTop/rowHeight)-3)):0,end=virtual?Math.min(filtered.length,start+13):filtered.length;
 return <section className="participant-panel"><div className="section-heading"><h2>Ishtirokchilar <span className="count-badge">{members.length}</span></h2>{managed&&<button className="text-button" onClick={onManage}>Boshqarish<Icon name="chevron" size={14}/></button>}</div>
  <label className="participant-search"><Icon name="search" size={19}/><span className="sr-only">Ishtirokchini ism bo‘yicha qidirish</span><input type="search" value={search} onChange={event=>{setSearch(event.target.value);setScrollTop(0);}} placeholder="Ism bo‘yicha qidirish"/>{search&&<button className="icon-button" title="Qidiruvni tozalash" aria-label="Qidiruvni tozalash" onClick={()=>{setSearch('');setScrollTop(0);}}><Icon name="x" size={16}/></button>}</label>
  <div ref={scrollRef} className={'participant-scroll'+(virtual?' is-virtual':'')} onScroll={virtual?event=>setScrollTop(event.currentTarget.scrollTop):undefined}>
   {filtered.length?<ul className="participant-list" style={virtual?{height:filtered.length*rowHeight,position:'relative'}:undefined}>{filtered.slice(start,end).map((member,index)=>{const participant=byIdentity.get(String(member.id));return <ParticipantItem key={member.id} member={member} present={Boolean(participant)} speaking={Boolean(participant?.isSpeaking)} micEnabled={Boolean(participant?.isMicrophoneEnabled)} connected={connected} isMe={member.id===user.id} position={positions.get(member.id)} hasFloor={floorId===member.id} style={virtual?{position:'absolute',top:(start+index)*rowHeight,height:rowHeight,left:0,right:0}:undefined}/>;})}</ul>:<EmptyState icon="search" title="Ishtirokchi topilmadi">Boshqa ism bilan qidirib ko‘ring.</EmptyState>}
  </div>
 </section>;
}
