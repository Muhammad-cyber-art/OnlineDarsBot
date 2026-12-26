import React,{useLayoutEffect,useState} from 'react';
import {AudioTrack,VideoTrack,useTracks} from '@livekit/components-react';
import {Track} from 'livekit-client';
import {chooseScreenAudio,playbackVolume} from './mediaPolicy.js';
import useTileFullscreen from './room/useTileFullscreen';
import Icon from './ui/Icon';

function SelectedRoomAudio({selected}){
 const tracks=useTracks([Track.Source.Microphone,Track.Source.ScreenShareAudio,Track.Source.Unknown],{onlySubscribed:true,updateOnlyOn:[]})
  .filter(ref=>!ref.participant.isLocal&&ref.publication.kind===Track.Kind.Audio);
 const activeMicCount=tracks.filter(ref=>ref.source!==Track.Source.ScreenShareAudio&&!ref.publication.isMuted&&ref.participant.isSpeaking).length||1;
 // Set volume before AudioTrack's attach effect so a newly arriving second video stays silent
 // and concurrent microphones stay balanced without muting earlier speakers.
 useLayoutEffect(()=>{
  for(const ref of tracks){
   ref.publication.track?.setVolume(playbackVolume(ref,selected,activeMicCount));
  }
 },[tracks,selected,activeMicCount]);
 return <div hidden>{tracks.map(ref=><AudioTrack key={ref.publication.trackSid} trackRef={ref} volume={playbackVolume(ref,selected,activeMicCount)}/>)}</div>;
}
export default function ScreenStage({children}){
 const screens=useTracks([Track.Source.ScreenShare]).filter(ref=>ref.publication.track);
 const audios=useTracks([Track.Source.ScreenShareAudio]).filter(ref=>ref.publication.track);
 const [preferred,setPreferred]=useState('auto');
 const {expandedId,setTileRef,toggle}=useTileFullscreen(screens.map(ref=>ref.publication.trackSid));
 const selected=chooseScreenAudio(screens,audios,preferred);
 const selectedScreen=screens.find(ref=>ref.participant.identity===selected);
 return <section className="stage screen-stage">
  {screens.length?<div className="screen-board">
   <div className="screen-audio-heading"><div><strong>Ekranlar · {screens.length}</strong>
    <p>Ekran ovozi: {selectedScreen?selectedScreen.participant.name||'Tanlangan ekran':'o‘chirilgan'}. Mikrofonlar alohida eshitiladi.</p>
   </div><button className="secondary" disabled={selected===null} onClick={()=>setPreferred(null)}>Ekran ovozini o‘chirish</button></div>
   <div className={'screen-tiles'+(screens.length>1?' multiple-screens':'')}>
    {screens.map(ref=>{
     const sid=ref.publication.trackSid,identity=ref.participant.identity,hasAudio=audios.some(audio=>audio.participant.identity===identity&&!audio.publication.isMuted),chosen=selected===identity,expanded=expandedId===sid;
     return <article ref={setTileRef(sid)} className={'screen-tile'+(chosen?' screen-audio-selected':'')+(expanded?' tile-expanded':'')} key={sid}>
      <div className="screen-tile-heading"><strong>{ref.participant.name||'Ishtirokchi'}{ref.participant.isLocal?' (siz)':''}</strong>
       <div className="screen-tile-actions">
        <button type="button" className={chosen?'':'secondary'} disabled={!hasAudio} aria-pressed={chosen}
         onClick={()=>setPreferred(chosen?null:identity)}>{chosen?'Ovozi tanlangan':hasAudio?'Ovozini eshitish':'Ekran audiosi yo‘q'}</button>
        <button type="button" className="secondary tile-fullscreen-btn" aria-pressed={expanded}
         aria-label={expanded?'Ekranni kichraytirish':'Ekranni kattalashtirish'}
         onClick={()=>toggle(sid)}><Icon name={expanded?'minimize':'maximize'} size={15}/><span>{expanded?'Kichraytirish':'Kattalashtirish'}</span></button>
       </div></div>
      <div className="tile-video-frame" onDoubleClick={()=>toggle(sid)}><VideoTrack trackRef={ref}/></div>
     </article>;
    })}
   </div>
   {screens.length>1&&<p className="selection-hint">Bir vaqtda bitta ekran ovozi tanlanadi. Bu tanlov faqat sizning eshitishingizga ta’sir qiladi. Asl video oynangizdagi ovoz ham yangrashi mumkin; sinovda quloqchin ishlating.</p>}
  </div>:children}
  <SelectedRoomAudio selected={selected}/>
 </section>;
}
