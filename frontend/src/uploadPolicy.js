// Keep below the cloud Bot API's 50 MB limit; matches the bounded DRF upload handler.
export const MAX_FILE_BYTES=45*1024*1024;
export function recordingDeliveryProblem(metadata){
 if(metadata.active)return 'Avval yozuvni to‘xtatib saqlang.';
 if(metadata.state&&metadata.state!=='ready')return 'Yozuv yakunlanmagan. Avval lokal nusxani yuklab olib tekshiring.';
 if(metadata.size>MAX_FILE_BYTES)return 'Yozuv bitta faylda saqlangan. Hajmi bot chegarasidan katta: yuklab olib Telegram ilovasi orqali yuboring.';
 return '';
}
