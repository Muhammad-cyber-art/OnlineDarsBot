import React,{useEffect,useState} from 'react';
import Icon from '../ui/Icon';
import {initials} from '../roomPresentation';

const roleLabels={teacher:'O‘qituvchi',admin:'Admin',student:'Talaba'};

function speakerRole(speaker,members){
 if(!speaker)return '';
 try{
  const meta=JSON.parse(speaker.metadata||'{}');
  if(meta.role&&roleLabels[meta.role])return roleLabels[meta.role];
 }catch{}
 const found=(members||[]).find(m=>String(m.id)===String(speaker.identity));
 return found?roleLabels[found.role]||'':'';
}

export default function ActiveSpeakerCard({speaker,speakers=[],connected,members}){
 const activeList=speakers.length?speakers:(speaker?[speaker]:[]);
 const lead=activeList[0]||null;
 const [level,setLevel]=useState(0);
 useEffect(()=>{
  setLevel(0);if(!activeList.length)return;
  const sample=()=>{
   const peak=activeList.reduce((max,person)=>Math.max(max,person.isSpeaking?Math.max(0,Math.min(1,person.audioLevel||0)):0),0);
   setLevel(peak);
  };
  sample();const timer=setInterval(sample,120);return()=>clearInterval(timer);
 },[activeList.map(person=>person.identity).join('|')]);
 const speakerName=lead?(lead.name||lead.identity||'Ishtirokchi'):'';
 const roleLabel=lead?speakerRole(lead,members):'';
 const headline=activeList.length>1
  ?`${activeList.slice(0,3).map(person=>person.name||person.identity||'Ishtirokchi').join(', ')}${activeList.length>3?` va yana ${activeList.length-3}`:''} gapiryapti`
  :(lead?`${speakerName} gapiryapti`:(connected?'Suhbat uchun joy':'Sizni darsda kutamiz'));
 const subtitle=activeList.length>1
  ?`${activeList.length} ta ishtirokchi bir vaqtda gaplashmoqda`
  :(lead?(roleLabel?`${roleLabel} · Mikrofon faol`:'Mikrofon faol'):connected?'Hozir hech kim gapirmayapti.':'Jonli darsga ulanib, suhbatga qo‘shiling.');
 return <section className={'active-speaker-card'+(lead?' has-speaker':'')} aria-label="Faol gapiruvchi">
  <div className="speaker-topline"><span><span className={'live-dot'+(!lead?' idle':'')}/>{activeList.length>1?`JONLI OVOZ · ${activeList.length}`:(lead?'JONLI OVOZ':'DARS OVOZI')}</span><Icon name="volume" size={19}/></div>
  <div className="speaker-content"><div className={'speaker-avatar'+(lead?' speaking-ring':'')}>{lead?(activeList.length>1?activeList.length:initials(speakerName)):<Icon name="mic" size={30}/>}</div><div className="speaker-name"><h2>{headline}</h2><p>{subtitle}</p></div></div>
  <div className="speaker-bottom"><span>{lead?'Ovoz faolligi':connected?'Ovoz kutilmoqda':'Mikrofon o‘z-o‘zidan yoqilmaydi'}</span><div className={'audio-waveform'+(lead?' waveform-active':'')} aria-label={lead?'Haqiqiy ovoz darajasi':'Ovoz faol emas'}>{Array.from({length:25},(_,i)=><i key={i} style={{height:(lead?4+Math.round(level*32*(0.35+((i*7)%13)/13)):4)+'px'}}/>)}</div></div>
 </section>;
}
