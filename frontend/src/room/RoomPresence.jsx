import React,{createContext,useContext} from 'react';
import useLiveRoster from './useLiveRoster';
import RoomHeader from './RoomHeader';
import ActiveSpeakerCard from './ActiveSpeakerCard';
import ParticipantList from './ParticipantList';

const PresenceContext=createContext(null);

// Audio activity only updates presence consumers. Recording, settings and
// delivery forms keep their state and do not rerender on every speaker event.
export function RoomPresenceProvider({room,connected,children}){
 const roster=useLiveRoster(room,connected);
 return <PresenceContext.Provider value={roster}>{children}</PresenceContext.Provider>;
}
export function PresenceHeader(props){
 const {onlineCount,speaker}=useContext(PresenceContext);
 return <RoomHeader {...props} onlineCount={onlineCount} speaker={speaker}/>;
}
export function PresenceSpeaker(props){
 const {speaker}=useContext(PresenceContext);
 return <ActiveSpeakerCard {...props} speaker={speaker}/>;
}
export function PresenceParticipants(props){
 const {byIdentity}=useContext(PresenceContext);
 return <ParticipantList {...props} byIdentity={byIdentity}/>;
}
