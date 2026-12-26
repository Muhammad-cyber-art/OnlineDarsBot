import {Track} from 'livekit-client';
export function canPublishSource(participant,source){
 const permission=participant?.permissions;
 if(!permission?.canPublish)return false;
 const sources=permission.canPublishSources||[];
 return sources.length===0||sources.includes(Track.sourceToProto(source));
}
export async function publishScreen(participant){
 if(!canPublishSource(participant,Track.Source.ScreenShare))throw new Error('Ekran ulashish ruxsati yo‘q yoki yaqinda o‘zgargan.');
 return participant.setScreenShareEnabled(true,{
  audio:canPublishSource(participant,Track.Source.ScreenShareAudio),
  resolution:{width:1280,height:720,frameRate:15}
 });
}
export async function toggleMicrophone(participant){
 if(participant.isMicrophoneEnabled)return participant.setMicrophoneEnabled(false);
 if(!canPublishSource(participant,Track.Source.Microphone))throw new Error('Mikrofon ruxsati yo‘q. O‘qituvchidan ruxsat so‘rang.');
 return participant.setMicrophoneEnabled(true);
}
function role(participant){
 try{return JSON.parse(participant.metadata||'{}').role;}catch{return '';}
}
export function chooseScreenAudio(screens,audios,preferred='auto'){
 if(preferred===null)return null;
 const audible=new Set(audios.filter(ref=>!ref.publication.isMuted).map(ref=>ref.participant.identity));
 const choices=screens.filter(ref=>audible.has(ref.participant.identity));
 if(choices.some(ref=>ref.participant.identity===preferred))return preferred;
 const priority={teacher:0,admin:1,student:2};
 return [...choices].sort((a,b)=>(priority[role(a.participant)]??3)-(priority[role(b.participant)]??3)||
  a.participant.identity.localeCompare(b.participant.identity))[0]?.participant.identity??null;
}
export function multiSpeakerGain(activeCount=1){
 if(activeCount>=4)return 0.75;
 if(activeCount===3)return 0.82;
 if(activeCount===2)return 0.9;
 return 1;
}
export function playbackVolume(ref,selected,activeSpeakerCount=1){
 if(ref.participant.isLocal)return 0;
 if(ref.source===Track.Source.ScreenShareAudio){
  if(ref.participant.identity!==selected)return 0;
  return activeSpeakerCount>=2?0.85:1;
 }
 // Never silence other speakers; gently normalize gain so 3-4+ voices stay clear without clipping.
 return multiSpeakerGain(activeSpeakerCount);
}
export function recordAudioAllowed(track,isLocal,hasLocalScreenAudio=true){
 // Each recording contains its own screen audio plus room conversation; remote screen audio is included when local screen audio is absent.
 return isLocal||!hasLocalScreenAudio||track?.source!==Track.Source.ScreenShareAudio;
}

export async function toggleCamera(participant){
 if(participant.isCameraEnabled)return participant.setCameraEnabled(false);
 if(!canPublishSource(participant,Track.Source.Camera))throw new Error('Kamera ruxsati yo‘q. O‘qituvchidan ruxsat so‘rang.');
 return participant.setCameraEnabled(true,{resolution:{width:640,height:360,frameRate:15}},
  {simulcast:false,videoEncoding:{maxBitrate:500000,maxFramerate:15},degradationPreference:'maintain-framerate'});
}
