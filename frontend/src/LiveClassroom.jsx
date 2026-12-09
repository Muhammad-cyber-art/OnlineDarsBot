import React from 'react';
import '@livekit/components-styles';
import MediaRoom from './MediaRoom';
import Classroom from './Classroom';
import {mediaError} from './recording';

export default function LiveClassroom({detail,connection,onFatal,setError,...props}){
 return <MediaRoom key={detail.id} connection={connection} onError={(problem,fatal=true)=>{setError(mediaError(problem));if(fatal)onFatal();}} onDisconnected={message=>{onFatal();if(message)setError(message);}}><Classroom key={detail.id} initial={detail} {...props} setError={setError}/></MediaRoom>;
}
