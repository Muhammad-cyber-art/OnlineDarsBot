import {Track} from 'livekit-client';

const WIDTH=1280,HEIGHT=720,FPS=15,PAD=12,GAP=12;

function sourceList(room,source){
 const list=[];
 const participants=[room.localParticipant,...(room.remoteParticipants?.values()||[])].filter(Boolean);
 for(const participant of participants){
  const publications=participant.videoTrackPublications?.values()||participant.trackPublications?.values()||[];
  for(const publication of publications){
   const track=publication.track;
   if(!track||publication.isMuted)continue;
   const media=track.mediaStreamTrack;
   if(!media||media.kind!=='video'||media.readyState!=='live')continue;
   const trackSource=publication.source??track.source;
   if(trackSource!==source)continue;
   list.push({
    id:media.id||publication.trackSid,
    media,
    source:trackSource,
    name:(participant.name||'Ishtirokchi')+(participant.isLocal?' (siz)':''),
    isLocal:Boolean(participant.isLocal),
   });
  }
 }
 return list;
}

function activeSpeakers(room){
 const names=[];
 const participants=[room.localParticipant,...(room.remoteParticipants?.values()||[])].filter(Boolean);
 for(const participant of participants){
  if(participant.isSpeaking)names.push((participant.name||'Ishtirokchi')+(participant.isLocal?' (siz)':''));
 }
 return names;
}

function drawTile(ctx,video,entry,box){
 ctx.save();
 ctx.fillStyle='#131E31';
 ctx.fillRect(box.x,box.y,box.w,box.h);
 ctx.strokeStyle='#2B3B55';
 ctx.lineWidth=2;
 ctx.strokeRect(box.x,box.y,box.w,box.h);
 if(video&&video.readyState>=2&&video.videoWidth>0&&video.videoHeight>0){
  const scale=Math.min(box.w/video.videoWidth,box.h/video.videoHeight);
  const drawW=video.videoWidth*scale,drawH=video.videoHeight*scale;
  const drawX=box.x+(box.w-drawW)/2,drawY=box.y+(box.h-drawH)/2;
  ctx.drawImage(video,drawX,drawY,drawW,drawH);
 }
 if(entry.name){
  ctx.font='600 15px system-ui, -apple-system, sans-serif';
  const label=entry.name.slice(0,32);
  const textW=Math.min(box.w-24,ctx.measureText(label).width+16);
  ctx.fillStyle='rgba(10, 16, 28, 0.78)';
  ctx.fillRect(box.x+8,box.y+box.h-34,textW,26);
  ctx.fillStyle='#F1F5F9';
  ctx.fillText(label,box.x+16,box.y+box.h-16,box.w-32);
 }
 ctx.restore();
}

function drawGrid(ctx,items,videos,area){
 if(!items.length)return;
 const cols=items.length===1?1:items.length<=4?2:3;
 const rows=Math.ceil(items.length/cols);
 const cellW=(area.w-GAP*(cols-1))/cols;
 const cellH=(area.h-GAP*(rows-1))/rows;
 items.forEach((entry,index)=>{
  const col=index%cols,row=Math.floor(index/cols);
  drawTile(ctx,videos.get(entry.id),entry,{
   x:area.x+col*(cellW+GAP),
   y:area.y+row*(cellH+GAP),
   w:cellW,
   h:cellH,
  });
 });
}

function drawStack(ctx,items,videos,area){
 if(!items.length)return;
 const cellH=(area.h-GAP*(items.length-1))/items.length;
 items.forEach((entry,index)=>{
  drawTile(ctx,videos.get(entry.id),entry,{
   x:area.x,
   y:area.y+index*(cellH+GAP),
   w:area.w,
   h:cellH,
  });
 });
}

export function createRoomCompositor(room,env=globalThis){
 const doc=env.document;
 const canvas=doc.createElement('canvas');
 canvas.width=WIDTH;canvas.height=HEIGHT;
 const ctx=canvas.getContext('2d');
 if(!ctx||typeof canvas.captureStream!=='function')throw new Error('Brauzer video kompozitorini qo‘llamaydi.');

 const host=doc.createElement('div');
 host.setAttribute('aria-hidden','true');
 host.style.cssText='position:fixed;left:0;top:0;width:2px;height:2px;opacity:0.001;pointer-events:none;overflow:hidden;';
 (doc.body||doc.documentElement).appendChild(host);

 const videos=new Map();
 let screens=[],cameras=[];

 function sync(){
  screens=sourceList(room,Track.Source.ScreenShare);
  cameras=sourceList(room,Track.Source.Camera);
  const current=new Map();
  for(const item of [...screens,...cameras])current.set(item.id,item);
  for(const [id,video] of videos){
   if(!current.has(id)){
    video.srcObject=null;video.remove();videos.delete(id);
   }
  }
  for(const [id,item] of current){
   if(videos.has(id))continue;
   const video=doc.createElement('video');
   video.muted=true;video.playsInline=true;video.autoplay=true;
   video.srcObject=new env.MediaStream([item.media]);
   host.appendChild(video);
   video.play?.().catch(()=>{});
   videos.set(id,video);
  }
 }

 function draw(){
  ctx.fillStyle='#0B1321';
  ctx.fillRect(0,0,WIDTH,HEIGHT);
  if(screens.length&&cameras.length){
   const sideW=280,mainW=WIDTH-PAD*2-GAP-sideW;
   drawGrid(ctx,screens,videos,{x:PAD,y:PAD,w:mainW,h:HEIGHT-PAD*2});
   drawStack(ctx,cameras,videos,{x:PAD+mainW+GAP,y:PAD,w:sideW,h:HEIGHT-PAD*2});
  }else if(screens.length){
   drawGrid(ctx,screens,videos,{x:PAD,y:PAD,w:WIDTH-PAD*2,h:HEIGHT-PAD*2});
  }else if(cameras.length){
   drawGrid(ctx,cameras,videos,{x:PAD,y:PAD,w:WIDTH-PAD*2,h:HEIGHT-PAD*2});
  }else{
   ctx.save();
   ctx.fillStyle='#131E31';
   ctx.fillRect(WIDTH/2-260,HEIGHT/2-95,520,190);
   ctx.strokeStyle='#29415E';
   ctx.lineWidth=2;
   ctx.strokeRect(WIDTH/2-260,HEIGHT/2-95,520,190);
   ctx.textAlign='center';
   ctx.fillStyle='#5CE1C6';
   ctx.font='600 18px system-ui, -apple-system, sans-serif';
   ctx.fillText('JONLI OVOZLI DARS YOZILMOQDA',WIDTH/2,HEIGHT/2-22);
   const speakers=activeSpeakers(room);
   ctx.fillStyle='#CBD5E1';
   ctx.font='500 20px system-ui, -apple-system, sans-serif';
   ctx.fillText(speakers.length?'Gapiryapti: '+speakers.join(', ').slice(0,48):'Audio chat faol',WIDTH/2,HEIGHT/2+24);
   ctx.restore();
  }
 }

 sync();
 draw();

 const stream=canvas.captureStream(FPS);
 const track=stream.getVideoTracks?.()[0]||stream.getTracks().find(item=>item.kind==='video');
 let worker=null,workerUrl='',timer=null;
 const tick=()=>{draw();track?.requestFrame?.();};
 if(typeof env.Worker==='function'&&typeof env.Blob==='function'&&typeof env.URL?.createObjectURL==='function'){
  try{
   const code=`const t=setInterval(()=>postMessage(0),${Math.round(1000/FPS)});onmessage=()=>clearInterval(t);`;
   workerUrl=env.URL.createObjectURL(new env.Blob([code],{type:'application/javascript'}));
   worker=new env.Worker(workerUrl);
   worker.onmessage=tick;
   worker.onerror=()=>{worker?.terminate();worker=null;if(!timer)timer=env.setInterval(tick,Math.round(1000/FPS));};
  }catch{
   worker=null;
  }
 }
 if(!worker)timer=env.setInterval(tick,Math.round(1000/FPS));

 return {
  stream,
  track,
  sync,
  get counts(){return {screens:screens.length,cameras:cameras.length};},
  stop(){
   if(timer)env.clearInterval(timer);
   if(worker){try{worker.postMessage('stop');}catch{}worker.terminate();}
   if(workerUrl)env.URL.revokeObjectURL(workerUrl);
   for(const video of videos.values()){video.srcObject=null;video.remove();}
   videos.clear();
   host.remove();
   stream.getTracks().forEach(item=>item.stop());
  },
 };
}
