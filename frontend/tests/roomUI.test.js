import test,{after} from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';
import {mkdtemp,rm,mkdir,readFile} from 'node:fs/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import path from 'node:path';

// Render real JSX components, with React's server renderer, without a live SFU.
const root=fileURLToPath(new URL('../',import.meta.url));
const cache=path.join(root,'node_modules','.cache');
await mkdir(cache,{recursive:true});
const dir=await mkdtemp(path.join(cache,'room-ui-'));
after(()=>rm(dir,{recursive:true,force:true}));
await build({stdin:{contents:`
 import React from 'react';
 import {renderToStaticMarkup} from 'react-dom/server';
 import RoomHeader from './src/room/RoomHeader.jsx';
 import ActiveSpeakerCard from './src/room/ActiveSpeakerCard.jsx';
 import ParticipantList from './src/room/ParticipantList.jsx';
 import BottomNavigation from './src/room/BottomNavigation.jsx';
 import ScreenShareButton from './src/room/ScreenShareButton.jsx';
 import AppShell from './src/ui/AppShell.jsx';
 import {ConfirmationModal} from './src/ui/Feedback.jsx';
 import {QueuePanel,ChatPanel} from './src/room/InteractionDrawer.jsx';
 import HandNotificationStack from './src/room/HandNotificationStack.jsx';
 import Classroom from './src/Classroom.jsx';
 import TeacherParticipantsDrawer from './src/room/TeacherParticipantsDrawer.jsx';
 import Icon from './src/ui/Icon.jsx';
 import {nextExpandedId} from './src/room/useTileFullscreen.js';
 import {RoomContext} from '@livekit/components-react';
 import {Room} from 'livekit-client';
 const components={RoomHeader,ActiveSpeakerCard,ParticipantList,BottomNavigation,Classroom,ScreenShareButton,TeacherParticipantsDrawer,AppShell,ConfirmationModal,QueuePanel,ChatPanel,HandNotificationStack,Icon};
 export {nextExpandedId};
 export function render(name,props){
  const element=React.createElement(components[name],props);
  return renderToStaticMarkup(name==='Classroom'?React.createElement(RoomContext.Provider,{value:new Room()},element):element);
 }
 `,resolveDir:root,loader:'jsx'},bundle:true,platform:'node',format:'esm',packages:'external',outfile:path.join(dir,'render.mjs'),logLevel:'silent'});
const storage=new Map();
globalThis.sessionStorage={getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)};
after(()=>{delete globalThis.sessionStorage;});
const {render}=await import(pathToFileURL(path.join(dir,'render.mjs')).href);

test('room header does not invent online or queue counts before connection',()=>{
 const html=render('RoomHeader',{detail:{title:'Test lesson',ended:false},connected:false,onlineCount:null});
 assert.match(html,/Onlayn soni aniqlanmagan/);assert.match(html,/Navbat yuklanmoqda/);
 assert.doesNotMatch(html,/>0 onlayn</);
});
test('active speaker idle state does not claim someone is speaking',()=>{
 const html=render('ActiveSpeakerCard',{connected:true,speaker:null});
 assert.match(html,/hech kim gapirmayapti/);assert.doesNotMatch(html,/HOZIR GAPIRMOQDA/);
});
test('chat and queue remain accessible before joining media; denied screen stays disabled',()=>{
 const html=render('BottomNavigation',{screenAllowed:false,screenReason:'Avval jonli darsga ulaning'});
 assert.equal((html.match(/disabled=""/g)||[]).length,1);
 assert.doesNotMatch(html,/Ulanmagan/);
 assert.match(html,/Avval jonli darsga ulaning/);
});
test('large participant rosters render a bounded window rather than thousands of rows',()=>{
 const members=Array.from({length:2000},(_,i)=>({id:i,name:'Student '+i,role:'student'}));
 const html=render('ParticipantList',{members,user:{id:0},byIdentity:new Map(),connected:false,managed:false});
 assert.equal((html.match(/class="participant-row /g)||[]).length,13);
 assert.match(html,/2000/);
});
test('student participant list contains no management controls',()=>{
 const html=render('ParticipantList',{members:[{id:7,name:'Aziza',role:'student'}],user:{id:7},byIdentity:new Map(),connected:true,managed:false});
 assert.doesNotMatch(html,/Boshqarish/);assert.match(html,/Hozir xonada emas/);
});

test('complete disconnected classroom renders existing media and management integrations safely',()=>{
 const html=render('Classroom',{initial:{id:'test-room',title:'Frontend lesson',role:'teacher',members:[{id:1,name:'Teacher',role:'teacher'}],removed_members:[],media:{available:false},ended:false},user:{id:1},busy:false,run:()=>{},setError:()=>{},notice:()=>{}});
 assert.match(html,/Frontend lesson/);assert.match(html,/Dars ekrani/);
 assert.match(html,/Boshqaruv/);assert.doesNotMatch(html,/Darsni tugatish/);
 assert.match(html,/Navbat yuklanmoqda/);assert.match(html,/Onlayn soni aniqlanmagan/);
 assert.match(html,/class="screen-share-button[^"]*"[^>]*disabled/);
 assert.match(html,/Ekran ulashish/);
});

test('recordings navigation stays enabled while a lesson room is open',()=>{
 const html=render('AppShell',{user:{id:1,name:'Teacher'},busy:false,inRoom:true,view:'rooms'});
 const nav=html.match(/<nav class="sidebar-nav">(.*?)<\/nav>/s)[1];
 assert.match(nav,/Dars yozuvlari/);assert.doesNotMatch(nav,/disabled/);
});

test('teacher screen sharing is visible and enabled when media permissions allow it',()=>{
 const html=render('ScreenShareButton',{enabled:false,allowed:true,busy:false});
 assert.match(html,/Ekran ulashish/);assert.doesNotMatch(html,/disabled/);
 const active=render('ScreenShareButton',{enabled:true,allowed:true,busy:false});
 assert.match(active,/Ekranni to‘xtatish/);assert.match(active,/aria-pressed="true"/);
 const denied=render('ScreenShareButton',{enabled:false,allowed:false,busy:false,reason:'Avval jonli darsga ulaning'});
 assert.match(denied,/disabled/);assert.match(denied,/Avval jonli darsga ulaning/);
});

test('recordings requested from the sidebar open the room library without leaving the classroom',()=>{
 const html=render('Classroom',{initial:{id:'test-room',title:'Frontend lesson',role:'teacher',members:[{id:1,name:'Teacher',role:'teacher'}],removed_members:[],media:{available:false},ended:false},user:{id:1},navigationRequest:{section:'materials'},busy:false,run:()=>{},setError:()=>{},notice:()=>{}});
 assert.match(html,/id="tab-materials"[^>]*aria-selected="true"/);
 assert.match(html,/id="panel-materials"[^>]*class="materials-panel"/);
 assert.match(html,/Dars ekrani/);
 assert.match(html,/Lokal yozuvlar/);
 assert.doesNotMatch(html,/Telegram’ga yuborish/);
});

const interaction={version:1,queue:[{user_id:2,name:'Aziza',raised_at:'2026-12-05T10:00:00Z'}],floor:null,my_position:1,can_manage:false,can_raise:true,unread_count:4,latest_id:1,last_read_id:0,ended:false};
test('active hand and unread badge show actual server state',()=>{
 const html=render('BottomNavigation',{activity:interaction,screenAllowed:false,handDisabled:false});
 assert.match(html,/4 ta o‘qilmagan xabar/);
 assert.match(html,/hand-raised/);assert.match(html,/O‘rningiz: 1/);
 assert.match(html,/Qo‘lni tushirish/);
});
test('student queue has no moderator controls and teacher sees next-speaker action',()=>{
 const student=render('QueuePanel',{state:interaction,user:{id:2}});
 assert.doesNotMatch(student,/Navbatdagiga so‘z berish|Navbatni tozalash|So‘zni yakunlash/);
 const teacher=render('QueuePanel',{state:{...interaction,can_manage:true,can_raise:false,my_position:null},user:{id:1}});
 assert.match(teacher,/Navbatdagiga so‘z berish/);
});
test('chat renders text safely and ended lessons do not show a send form',()=>{
 const activity={state:interaction,messages:[{id:1,user_id:2,name:'Aziza',text:'<script>alert(1)</script>',created_at:'2026-12-05T10:00:00Z'}]};
 const html=render('ChatPanel',{activity,user:{id:1},ended:true});
 assert.match(html,/&lt;script&gt;/);assert.doesNotMatch(html,/<script>/);
 assert.doesNotMatch(html,/class="chat-compose"/);assert.match(html,/Chat tarixini o‘qishingiz mumkin/);
});
test('hand notification corner popup renders student name and actions',()=>{
 const html=render('HandNotificationStack',{items:[{key:'1',user_id:9,name:'Eshmatov Toshmat'}],onOpenQueue:()=>{},onDismiss:()=>{}});
 assert.match(html,/Eshmatov Toshmat qo‘l ko‘tardi/);
 assert.match(html,/Navbat/);
});
test('teacher sidebar includes Telegram groups navigation',()=>{
 const html=render('AppShell',{user:{id:1,name:'Teacher',is_teacher:true},busy:false,inRoom:false,view:'groups'});
 assert.match(html,/Telegram guruhlar/);
 const inRoomHtml=render('AppShell',{user:{id:1,name:'Teacher',is_teacher:true},busy:false,inRoom:true,view:'rooms'});
 const nav=inRoomHtml.match(/<nav class="sidebar-nav">(.*?)<\/nav>/s)[1];
 assert.match(nav,/Telegram guruhlar/);
 assert.doesNotMatch(nav,/disabled/);
});
test('active speaker shows profile initials, role and gapiryapti label',()=>{
 const speaker={identity:'5',name:'Muhammad',metadata:'{"role":"teacher"}',isSpeaking:true,audioLevel:0.6};
 const card=render('ActiveSpeakerCard',{connected:true,speaker,members:[{id:5,name:'Muhammad',role:'teacher'}]});
 assert.match(card,/Muhammad gapiryapti/);
 assert.match(card,/O‘qituvchi/);
 assert.match(card,/>M</);
 const header=render('RoomHeader',{detail:{title:'Matematika',ended:false,members:[{id:5,name:'Muhammad',role:'teacher'}]},connected:true,onlineCount:2,speaker});
 assert.match(header,/Muhammad.*gapiryapti/);
 assert.match(header,/O‘qituvchi/);
});
test('connect button is inside screen container and participants section follows media panels',()=>{
 const html=render('Classroom',{initial:{id:'test-room',title:'Frontend lesson',role:'teacher',members:[{id:1,name:'Teacher',role:'teacher'}],removed_members:[],media:{available:true},ended:false},user:{id:1},busy:false,run:()=>{},setError:()=>{},notice:()=>{}});
 const mediaSection=html.match(/<section class="media-section">.*?<\/section>/s)[0];
 assert.match(mediaSection,/class="connect-cta"/);
 assert.match(mediaSection,/Darsga ulanish/);
 assert.ok(html.indexOf('class="media-section"') < html.indexOf('class="live-room-people"'));
});
test('confirmation modal renders inline error inside dialog',()=>{
 const html=render('ConfirmationModal',{open:true,title:'Tasdiqlash',error:'Server xatosi',onCancel:()=>{},onConfirm:()=>{},children:'Davom etasizmi?'});
 assert.match(html,/class="activity-error"/);
 assert.match(html,/Server xatosi/);
});
test('classroom and sidebar provide a Mening darslarim back button while in room',()=>{
 const shell=render('AppShell',{user:{id:1,name:'Teacher',is_teacher:true},busy:false,inRoom:true,view:'rooms',onBackToRooms:()=>{}});
 const nav=shell.match(/<nav class="sidebar-nav">(.*?)<\/nav>/s)[1];
 assert.match(nav,/Mening darslarim/);
 assert.match(nav,/Jonli xona/);
 const roomHtml=render('Classroom',{initial:{id:'test-room',title:'Frontend lesson',role:'teacher',members:[{id:1,name:'Teacher',role:'teacher'}],removed_members:[],media:{available:true},ended:false},user:{id:1},busy:false,run:()=>{},leave:()=>{},setError:()=>{},notice:()=>{}});
 assert.match(roomHtml,/class="text-button back-to-rooms"/);
 assert.match(roomHtml,/Mening darslarim/);
});
test('classroom reserves bottom padding above the fixed bottom navigation bar',async()=>{
 for(const cssPath of ['../src/styles/room.css','../src/styles/responsive.css']){
  const css=await readFile(new URL(cssPath,import.meta.url),'utf8');
  assert.match(css,/\.classroom\s*\{[^}]*calc\(var\(--bottom-height\)\s*\+\s*env\(safe-area-inset-bottom\)/s);
 }
});
test('fullscreen controls and styles exist for both screen share and camera tiles',async()=>{
 const {nextExpandedId}=await import(pathToFileURL(path.join(dir,'render.mjs')).href);
 assert.equal(nextExpandedId('sid-1',['sid-1','sid-2']),'sid-1');
 assert.equal(nextExpandedId('sid-1',['sid-2']),null);
 assert.match(render('Icon',{name:'maximize'}),/class="[^"]*lucide-maximize-2[^"]*icon/);
 assert.match(render('Icon',{name:'minimize'}),/class="[^"]*lucide-minimize-2[^"]*icon/);
 assert.match(render('Icon',{name:'pause'}),/class="[^"]*lucide-pause[^"]*icon/);
 assert.match(render('Icon',{name:'play'}),/class="[^"]*lucide-play[^"]*icon/);
 for(const src of ['../src/ScreenStage.jsx','../src/CameraPanel.jsx']){
  const code=await readFile(new URL(src,import.meta.url),'utf8');
  assert.match(code,/tile-fullscreen-btn/);
  assert.match(code,/tile-expanded/);
  assert.match(code,/Kattalashtirish/);
 }
 const roomCss=await readFile(new URL('../src/styles/room.css',import.meta.url),'utf8');
 assert.match(roomCss,/\.tile-expanded\s*\{[^}]*position:\s*fixed/s);
 assert.match(roomCss,/\.screen-tile\.tile-expanded video,\s*\.camera-tile\.tile-expanded video/s);
});

test('recording is always manual and available without active screen sharing',async()=>{
 const classroomCode=await readFile(new URL('../src/Classroom.jsx',import.meta.url),'utf8');
 const shareFn=classroomCode.match(/async function share\(\)\{[\s\S]*?\n \}/)?.[0]||'';
 assert.ok(shareFn.length>0);
 assert.doesNotMatch(shareFn,/startRecording/);
 assert.doesNotMatch(shareFn,/stopRecording/);
 assert.doesNotMatch(classroomCode,/isScreenShareEnabled&&<div className="recording-controls">/);
 assert.match(classroomCode,/\{managed&&!detail\.ended&&\(connected\|\|recording\)&&<div className="recording-controls">/);
});

test('multiple concurrent speakers are displayed cleanly in ActiveSpeakerCard and QueuePanel',()=>{
 const speakers=[
  {identity:'1',name:'Ali',metadata:'{"role":"student"}',isSpeaking:true,audioLevel:0.4},
  {identity:'2',name:'Vali',metadata:'{"role":"student"}',isSpeaking:true,audioLevel:0.5},
  {identity:'3',name:'Aziza',metadata:'{"role":"student"}',isSpeaking:true,audioLevel:0.6},
 ];
 const card=render('ActiveSpeakerCard',{connected:true,speaker:speakers[0],speakers,members:[]});
 assert.match(card,/Ali, Vali, Aziza gapiryapti/);
 assert.match(card,/3 ta ishtirokchi bir vaqtda gaplashmoqda/);
 const queueHtml=render('QueuePanel',{
  state:{
   ...interaction,
   can_manage:true,
   can_raise:false,
   speakers:[{user_id:10,name:'Ali'},{user_id:11,name:'Vali'}],
  },
  user:{id:1},
 });
 assert.match(queueHtml,/So‘z berish/);
 assert.match(queueHtml,/Ali/);
 assert.match(queueHtml,/Vali/);
 assert.doesNotMatch(queueHtml,/disabled=""[^>]*>.*Navbatdagiga so‘z berish/);
});

test('stage media dock renders 3 icon-only buttons in one row and teacher drawer exposes icon moderation controls',async()=>{
 const html=render('Classroom',{initial:{id:'test-room',title:'Frontend lesson',role:'teacher',can_camera:true,members:[{id:1,name:'Teacher',role:'teacher'},{id:2,name:'Aziza',role:'student',can_mic:true,can_screen:false}],removed_members:[],media:{available:true},ended:false},user:{id:1},busy:false,run:()=>{},setError:()=>{},notice:()=>{}});
 const dockMatch=html.match(/<div class="stage-media-dock"[^>]*>(.*?)<\/div>/s);
 assert.ok(dockMatch,'stage-media-dock must exist below the screen');
 assert.equal((dockMatch[1].match(/<button\b/g)||[]).length,3);
 assert.doesNotMatch(dockMatch[1],/>[A-Za-zÀ-ž]+</,'media dock buttons must be icon-only with no visible text');
 const drawer=render('TeacherParticipantsDrawer',{
  detail:{role:'teacher',ended:false,members:[{id:1,name:'Teacher',role:'teacher'},{id:2,name:'Aziza',role:'student',can_mic:true,can_screen:false}]},
  user:{id:1},byIdentity:new Map([['2',{isSpeaking:false}]]),connected:true,busy:false,run:()=>{},onAction:()=>{},onMuteAll:()=>{},
 });
 assert.match(drawer,/teacher-edge-handle/);
 assert.match(drawer,/teacher-participants-drawer/);
 assert.match(drawer,/Aziza/);
 assert.match(drawer,/member-icon-btn/);
 const roomCss=await readFile(new URL('../src/styles/room.css',import.meta.url),'utf8');
 assert.match(roomCss,/\.connect-cta\s*\{[^}]*#F97316/s);
});
