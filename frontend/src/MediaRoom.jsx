import React,{useEffect,useRef,useState} from 'react';
import {RoomContext} from '@livekit/components-react';
import {Room,RoomEvent,AudioPresets,LogLevel,setLogLevel} from 'livekit-client';
import {MediaConnection,disconnectMessage} from './mediaConnection';
import {watchMediaEvents} from './mediaDiagnostics.js';

// Keep dual-PC signaling explicit. Server 1.13.11 echoes the SDP IDs required by this SDK.
export const ROOM_OPTIONS={
 singlePeerConnection:false,adaptiveStream:true,dynacast:true,
 audioCaptureDefaults:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},
 publishDefaults:{simulcast:false,degradationPreference:'maintain-framerate',audioPreset:AudioPresets.speech,screenShareEncoding:{maxBitrate:1200000,maxFramerate:15}}
};
setLogLevel(LogLevel.warn);

export default function MediaRoom({connection,onError,onDisconnected,children}){
 const callbacks=useRef({onError,onDisconnected});callbacks.current={onError,onDisconnected};
 const [room]=useState(()=>new Room(ROOM_OPTIONS));
 const [controller]=useState(()=>new MediaConnection(room,error=>callbacks.current.onError(error)));
 useEffect(()=>{
  const stopHistory=watchMediaEvents(room);
  const mediaError=error=>callbacks.current.onError(error,false);
  const disconnected=reason=>{
   if(controller.disposed||controller.transitioning)return;
   callbacks.current.onDisconnected(disconnectMessage(reason));
  };
  room.on(RoomEvent.MediaDevicesError,mediaError).on(RoomEvent.Disconnected,disconnected);
  return ()=>{
   room.off(RoomEvent.MediaDevicesError,mediaError).off(RoomEvent.Disconnected,disconnected);
   stopHistory();controller.dispose();
  };
 },[room,controller]);
 useEffect(()=>{controller.set(connection);},[controller,connection?.token,connection?.url]);
 return <RoomContext.Provider value={room}>{children}</RoomContext.Provider>;
}
