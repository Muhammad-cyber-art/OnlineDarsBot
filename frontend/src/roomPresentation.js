export function initials(name=''){
 return name.trim().split(/\s+/).filter(Boolean).slice(0,2).map(part=>Array.from(part)[0]).join('').toLocaleUpperCase()||'?';
}
export function participantPresentation(member,participant,connected){
 if(!connected)return {online:false,speaking:false,status:'Jonli ulanish tekshirilmagan',tone:'muted',icon:'wifiOff'};
 if(!participant)return {online:false,speaking:false,status:'Hozir xonada emas',tone:'muted',icon:'wifiOff'};
 if(participant.isSpeaking&&!participant.isMicrophoneEnabled)return {online:true,speaking:false,status:'Tinglayapti',tone:'neutral',icon:'headphones'};
 if(participant.isSpeaking)return {online:true,speaking:true,status:'Gapiryapti',tone:'active',icon:'volume'};
 if(!participant.isMicrophoneEnabled)return {online:true,speaking:false,status:'Mikrofon o‘chirilgan',tone:'muted',icon:'micOff'};
 return {online:true,speaking:false,status:'Mikrofon yoqilgan',tone:'neutral',icon:'mic'};
}
export function filterParticipants(members,query){
 const normalized=query.trim().toLocaleLowerCase();
 return members.filter(member=>member.name.toLocaleLowerCase().includes(normalized));
}
