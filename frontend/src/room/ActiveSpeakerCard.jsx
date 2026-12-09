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

export default function ActiveSpeakerCard({speaker,connected,members}){
 const [level,setLevel]=useState(0);
 useEffect(()=>{
  setLevel(0);if(!speaker)return;
  const sample=()=>setLevel(speaker.isSpeaking?Math.max(0,Math.min(1,speaker.audioLevel||0)):0);
  sample();const timer=setInterval(sample,120);return()=>clearInterval(timer);
 },[speaker]);
 const speakerName=speaker?(speaker.name||speaker.identity||'Ishtirokchi'):'';
 const roleLabel=speaker?speakerRole(speaker,members):'';
 return <section className={'active-speaker-card'+(speaker?' has-speaker':'')} aria-label="Faol gapiruvchi">
  <div className="speaker-topline"><span><span className={'live-dot'+(!speaker?' idle':'')}/>{speaker?'JONLI OVOZ':'DARS OVOZI'}</span><Icon name="volume" size={19}/></div>
  <div className="speaker-content"><div className={'speaker-avatar'+(speaker?' speaking-ring':'')}>{speaker?initials(speakerName):<Icon name="mic" size={30}/>}</div><div className="speaker-name"><h2>{speaker?`${speakerName} gapiryapti`:(connected?'Suhbat uchun joy':'Sizni darsda kutamiz')}</h2><p>{speaker?(roleLabel?`${roleLabel} · Mikrofon faol`:'Mikrofon faol'):connected?'Hozir hech kim gapirmayapti.':'Jonli darsga ulanib, suhbatga qo‘shiling.'}</p></div></div>
  <div className="speaker-bottom"><span>{speaker?'Ovoz faolligi':connected?'Ovoz kutilmoqda':'Mikrofon o‘z-o‘zidan yoqilmaydi'}</span><div className={'audio-waveform'+(speaker?' waveform-active':'')} aria-label={speaker?'Haqiqiy ovoz darajasi':'Ovoz faol emas'}>{Array.from({length:25},(_,i)=><i key={i} style={{height:(speaker?4+Math.round(level*32*(0.35+((i*7)%13)/13)):4)+'px'}}/>)}</div></div>
 </section>;
}
