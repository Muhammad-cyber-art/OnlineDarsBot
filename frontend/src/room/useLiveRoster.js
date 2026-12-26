import {useEffect,useState} from 'react';
import {RoomEvent} from 'livekit-client';

export default function useLiveRoster(room,connected){
 const [,update]=useState(0);
 useEffect(()=>{
  const refresh=()=>update(value=>value+1);
  const events=[RoomEvent.ActiveSpeakersChanged,RoomEvent.ParticipantConnected,RoomEvent.ParticipantDisconnected,RoomEvent.TrackMuted,RoomEvent.TrackUnmuted,RoomEvent.TrackPublished,RoomEvent.TrackUnpublished,RoomEvent.LocalTrackPublished,RoomEvent.LocalTrackUnpublished,RoomEvent.ParticipantMetadataChanged,RoomEvent.ConnectionStateChanged];
  events.forEach(event=>room.on(event,refresh));
  return()=>events.forEach(event=>room.off(event,refresh));
 },[room]);
 const participants=connected?[room.localParticipant,...room.remoteParticipants.values()]:[];
 const byIdentity=new Map(participants.map(participant=>[participant.identity,participant]));
 const speakers=connected?room.activeSpeakers.filter(participant=>participant.isSpeaking&&participant.isMicrophoneEnabled):[];
 const speaker=speakers[0]||null;
 return {byIdentity,speaker,speakers,onlineCount:connected?participants.length:null};
}
