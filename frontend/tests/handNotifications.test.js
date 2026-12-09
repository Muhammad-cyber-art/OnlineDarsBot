import test from 'node:test';
import assert from 'node:assert/strict';
import {createHandTracker,sendBrowserHandNotification} from '../src/room/handNotifications.js';

test('hand tracker ignores initial queue and notifies only on newly raised hands for managers',()=>{
 const tracker=createHandTracker();
 assert.deepEqual(tracker.update({can_manage:true,ended:false,queue:[{user_id:2,name:'Ali'}]},1),[]);
 assert.deepEqual(tracker.update({can_manage:true,ended:false,queue:[{user_id:2,name:'Ali'},{user_id:3,name:'Eshmatov Toshmat'}]},1),[{user_id:3,name:'Eshmatov Toshmat'}]);
 assert.deepEqual(tracker.update({can_manage:true,ended:false,queue:[{user_id:2,name:'Ali'},{user_id:3,name:'Eshmatov Toshmat'}]},1),[]);
 assert.deepEqual(tracker.update({can_manage:true,ended:false,queue:[{user_id:2,name:'Ali'}]},1),[]);
 assert.deepEqual(tracker.update({can_manage:true,ended:false,queue:[{user_id:2,name:'Ali'},{user_id:3,name:'Eshmatov Toshmat'}]},1),[{user_id:3,name:'Eshmatov Toshmat'}]);
 assert.deepEqual(tracker.update({can_manage:false,ended:false,queue:[{user_id:4,name:'Vali'}]},1),[]);
 assert.deepEqual(tracker.update({can_manage:true,ended:true,queue:[{user_id:5,name:'Salim'}]},1),[]);
});

test('browser notification triggers only when permission is granted and formats hand-raise message',()=>{
 const calls=[];
 class FakeNotification{
  static permission='granted';
  constructor(title,options){calls.push({title,options});this.close=()=>{this.closed=true;};}
 }
 let focused=false,opened=false;
 const item=sendBrowserHandNotification({user_id:7,name:'Eshmatov Toshmat'},{
  roomId:'room-1',
  roomTitle:'Matematika',
  onOpen:()=>{opened=true;},
  scope:{Notification:FakeNotification,focus:()=>{focused=true;}}
 });
 assert.equal(calls.length,1);
 assert.equal(calls[0].title,'Matematika');
 assert.equal(calls[0].options.body,'Eshmatov Toshmat qo‘l ko‘tardi');
 item.onclick();
 assert.equal(focused,true);
 assert.equal(opened,true);
 assert.equal(item.closed,true);

 const denied=sendBrowserHandNotification({user_id:8,name:'Ali'},{scope:{Notification:{permission:'denied'}}});
 assert.equal(denied,null);
});
