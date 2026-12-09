export const ACTIVITY_TOPIC='classroom.activity.v1';
export function mergeMessages(previous,incoming,limit=500){
 const byId=new Map(previous.map(message=>[message.id,message]));
 for(const message of incoming)byId.set(message.id,message);
 return [...byId.values()].sort((a,b)=>a.id-b.id).slice(-limit);
}
export function serverActivityEvent(payload,participant,topic){
 // Browser-published data never becomes trusted state. Even server events only
 // trigger an authenticated API read; their payload is not rendered.
 return !participant&&topic===ACTIVITY_TOPIC;
}
export function canMarkChatRead({panel,visible,atBottom,latestId,lastReadId}){
 return panel==='chat'&&visible&&atBottom&&latestId>lastReadId;
}
