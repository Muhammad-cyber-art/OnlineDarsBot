import React,{useEffect,useState} from 'react';
import {VideoTrack,useTracks,useLocalParticipant,useRoomContext,useConnectionState} from '@livekit/components-react';
import {Track,ConnectionState} from 'livekit-client';
import {canPublishSource,toggleCamera} from './mediaPolicy.js';
import {mediaError} from './recording.js';
import Icon from './ui/Icon';
export default function CameraPanel({allowed,busy,run,onError}){
 const room=useRoomContext(),state=useConnectionState();
 const {localParticipant,isCameraEnabled}=useLocalParticipant();
 const cameras=useTracks([Track.Source.Camera]).filter(ref=>ref.publication.track&&!ref.publication.isMuted);
 const [devices,setDevices]=useState([]),[device,setDevice]=useState('');
 const connected=state===ConnectionState.Connected,supported=Boolean(navigator.mediaDevices?.getUserMedia);
 const permitted=allowed&&canPublishSource(localParticipant,Track.Source.Camera);
 useEffect(()=>{
  if(isCameraEnabled&&!permitted)localParticipant.setCameraEnabled(false).catch(error=>onError(mediaError(error)));
 },[permitted,isCameraEnabled,localParticipant]);
 useEffect(()=>{
  if(!isCameraEnabled||!navigator.mediaDevices?.enumerateDevices)return;
  let disposed=false;
  const refresh=async()=>{
   try{
    const list=(await navigator.mediaDevices.enumerateDevices()).filter(item=>item.kind==='videoinput');
    if(disposed)return;setDevices(list);
    setDevice(localParticipant.getTrackPublication(Track.Source.Camera)?.track?.mediaStreamTrack?.getSettings?.()?.deviceId||'');
   }catch{if(!disposed)onError('Kameralar ro‘yxatini olib bo‘lmadi.');}
  };
  refresh();navigator.mediaDevices.addEventListener?.('devicechange',refresh);
  return ()=>{disposed=true;navigator.mediaDevices.removeEventListener?.('devicechange',refresh);};
 },[isCameraEnabled,localParticipant]);
 if(!allowed&&!cameras.length&&!isCameraEnabled)return null;
 return <section className="card camera-panel">
  <div className="section-heading"><h2><Icon name="camera" size={18}/>Jonli kamera</h2>
   {(allowed||isCameraEnabled)&&<button title={!connected?"Avval jonli darsga ulaning":""} disabled={busy||!connected||(!permitted&&!isCameraEnabled)||(!supported&&!isCameraEnabled)}
    onClick={()=>run(async()=>{try{await toggleCamera(localParticipant);}catch(error){throw new Error(mediaError(error));}})}><Icon name="camera" size={17}/>{isCameraEnabled?'Kamerani o‘chirish':'Kamerani yoqish'}</button>}</div>
  {allowed&&!supported&&<p>Kamera uchun HTTPS manzilda Chrome yoki Edge orqali oching.</p>}
  {allowed&&<p className="selection-hint">Kamera mikrofonni avtomatik yoqmaydi. Jonli kamera hozircha lokal ekran yozuviga qo‘shilmaydi.</p>}
  {isCameraEnabled&&devices.length>1&&<label>Kamera<select disabled={busy||!connected} value={device} onChange={event=>{
   const id=event.target.value;run(async()=>{await room.switchActiveDevice('videoinput',id);setDevice(id);});
  }}>{devices.map((item,index)=><option key={item.deviceId} value={item.deviceId}>{item.label||'Kamera '+(index+1)}</option>)}</select></label>}
  <div className="camera-tiles">{cameras.map(ref=><article className="camera-tile" key={ref.publication.trackSid}>
   <strong>{ref.participant.name||'Ishtirokchi'}{ref.participant.isLocal?' (siz)':''}</strong>
   <VideoTrack trackRef={ref}/>
  </article>)}</div>
  {!cameras.length&&<p>Kamera hozircha yoqilmagan.</p>}
 </section>;
}
