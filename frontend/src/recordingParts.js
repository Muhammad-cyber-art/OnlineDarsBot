// Decimal GB: leave headroom below Telegram's ordinary 2 GB file ceiling.
export const RECORDING_PART_BYTES=1_800_000_000;
export function recordingFileName(item){
 if(!item.sessionId)return 'lesson-'+item.created+'.webm';
 return 'lesson-'+item.sessionCreated+'-'+item.sessionId.slice(0,8)+'-part-'+String(item.part||1).padStart(3,'0')+'.webm';
}
export function compareRecordings(a,b){
 return (b.sessionCreated??b.created)-(a.sessionCreated??a.created)||
  (a.sessionId||'').localeCompare(b.sessionId||'')||(a.part||1)-(b.part||1)||a.created-b.created;
}
