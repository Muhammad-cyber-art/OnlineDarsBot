import React,{useLayoutEffect,useState} from 'react';
import {AudioTrack,VideoTrack,useTracks} from '@livekit/components-react';
import {Track} from 'livekit-client';
import {chooseScreenAudio,playbackVolume} from './mediaPolicy.js';

function SelectedRoomAudio({selected}){
 const tracks=useTracks([Track.Source.Microphone,Track.Source.ScreenShareAudio,Track.Source.Unknown],{onlySubscribed:true,updateOnlyOn:[]})
  .filter(ref=>!ref.participant.isLocal&&ref.publication.kind===Track.Kind.Audio);
 // Set volume before AudioTrack's attach effect so a newly arriving second video stays silent.
 useLayoutEffect(()=>{for(const ref of tracks)ref.publication.track?.setVolume(playbackVolume(ref,selected));},[tracks,selected]);
 return <div hidden>{tracks.map(ref=><AudioTrack key={ref.publication.trackSid} trackRef={ref} volume={playbackVolume(ref,selected)}/>)}</div>;
}
export default function ScreenStage({children}){
 const screens=useTracks([Track.Source.ScreenShare]).filter(ref=>ref.publication.track);
 const audios=useTracks([Track.Source.ScreenShareAudio]).filter(ref=>ref.publication.track);
 const [preferred,setPreferred]=useState('auto');
 const selected=chooseScreenAudio(screens,audios,preferred);
 const selectedScreen=screens.find(ref=>ref.participant.identity===selected);
 return <section className="stage screen-stage">
  {screens.length?<div className="screen-board">
   <div className="screen-audio-heading"><div><strong>Ekranlar · {screens.length}</strong>
    <p>Ekran ovozi: {selectedScreen?selectedScreen.participant.name||'Tanlangan ekran':'o‘chirilgan'}. Mikrofonlar alohida eshitiladi.</p>
   </div><button className="secondary" disabled={selected===null} onClick={()=>setPreferred(null)}>Ekran ovozini o‘chirish</button></div>
   <div className={'screen-tiles'+(screens.length>1?' multiple-screens':'')}>
    {screens.map(ref=>{
     const identity=ref.participant.identity,hasAudio=audios.some(audio=>audio.participant.identity===identity&&!audio.publication.isMuted),chosen=selected===identity;
     return <article className={'screen-tile'+(chosen?' screen-audio-selected':'')} key={ref.publication.trackSid}>
      <div className="screen-tile-heading"><strong>{ref.participant.name||'Ishtirokchi'}{ref.participant.isLocal?' (siz)':''}</strong>
       <button className={chosen?'':'secondary'} disabled={!hasAudio} aria-pressed={chosen}
        onClick={()=>setPreferred(chosen?null:identity)}>{chosen?'Ovozi tanlangan':hasAudio?'Ovozini eshitish':'Ekran audiosi yo‘q'}</button></div>
      <VideoTrack trackRef={ref}/>
     </article>;
    })}
   </div>
   {screens.length>1&&<p className="selection-hint">Bir vaqtda bitta ekran ovozi tanlanadi. Bu tanlov faqat sizning eshitishingizga ta’sir qiladi. Asl video oynangizdagi ovoz ham yangrashi mumkin; sinovda quloqchin ishlating.</p>}
  </div>:children}
  <SelectedRoomAudio selected={selected}/>
 </section>;
}
