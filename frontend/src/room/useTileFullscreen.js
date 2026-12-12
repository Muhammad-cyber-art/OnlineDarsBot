import {useCallback,useEffect,useRef,useState} from 'react';

export function nextExpandedId(currentId,activeIds){
 return currentId&&activeIds.includes(currentId)?currentId:null;
}

export default function useTileFullscreen(activeIds){
 const [expandedId,setExpandedId]=useState(null);
 const tileRefs=useRef(new Map());

 const setTileRef=useCallback(id=>node=>{
  if(node)tileRefs.current.set(id,node);
  else tileRefs.current.delete(id);
 },[]);

 const exit=useCallback(()=>{
  setExpandedId(null);
  if(typeof document!=='undefined'&&document.fullscreenElement){
   document.exitFullscreen?.().catch(()=>{});
  }
 },[]);

 const toggle=useCallback(id=>{
  setExpandedId(previous=>{
   if(previous===id){
    if(typeof document!=='undefined'&&document.fullscreenElement){
     document.exitFullscreen?.().catch(()=>{});
    }
    return null;
   }
   const node=tileRefs.current.get(id);
   if(node?.requestFullscreen){
    node.requestFullscreen().catch(()=>{});
   }
   return id;
  });
 },[]);

 const activeKey=activeIds.join('|');
 useEffect(()=>{
  setExpandedId(previous=>{
   const next=nextExpandedId(previous,activeIds);
   if(previous&&!next&&typeof document!=='undefined'&&document.fullscreenElement){
    document.exitFullscreen?.().catch(()=>{});
   }
   return next;
  });
 },[activeKey]);

 useEffect(()=>{
  if(!expandedId||typeof document==='undefined')return;
  const previousOverflow=document.body.style.overflow;
  document.body.style.overflow='hidden';
  const onKey=event=>{if(event.key==='Escape')exit();};
  const onFullscreenChange=()=>{
   if(!document.fullscreenElement)setExpandedId(null);
  };
  document.addEventListener('keydown',onKey);
  document.addEventListener('fullscreenchange',onFullscreenChange);
  return()=>{
   document.body.style.overflow=previousOverflow;
   document.removeEventListener('keydown',onKey);
   document.removeEventListener('fullscreenchange',onFullscreenChange);
  };
 },[expandedId,exit]);

 return {expandedId,setTileRef,toggle,exit};
}
