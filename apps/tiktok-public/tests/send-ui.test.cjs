const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs');const ts=require('typescript');const vm=require('node:vm');
test('UI renders a fixed stop notice without internal ledger fields',()=>{
 assert.ok(fs.existsSync('app/studio/send-safety-view.tsx'),'missing fixed safety notice');
 const out=ts.transpileModule(fs.readFileSync('app/studio/send-safety-view.tsx','utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;const exports={};vm.runInNewContext(out,{exports,require});
 const React=require('react'),render=require('react-dom/server').renderToStaticMarkup;
 for(const code of ['SANDBOX_SEND_LIMIT','SEND_SAFETY_NOT_READY','ACCOUNT_DELETION_PENDING']){const html=render(React.createElement(exports.SendSafetyNotice,{gate:{allowed:false,code,ownerKey:'canary',grant_id:'canary'}}));assert(html.includes(code));assert(!html.includes('canary'));}
 assert.equal(render(React.createElement(exports.SendSafetyNotice,{gate:{allowed:true,code:'READY'}})),'');
});
test('send button checks the server gate and treats missing data as blocked',async()=>{assert.ok(fs.existsSync('lib/send-ui.mjs'));const {sendBlocked}=await import('../lib/send-ui.mjs');assert.equal(sendBlocked({sendGate:{allowed:true}}),false);for(const me of [{},{sendGate:{allowed:false}},{deleting:true,sendGate:{allowed:true}},null])assert.equal(sendBlocked(me),true)});

test('review upload requires fresh consent, correct destination and one saved MP4',async()=>{
 const {canPrepare,canSend}=await import('../lib/send-ui.mjs');
 const me={sendGate:{allowed:true},tiktokEnabled:true,mediaVerified:true,mode:'sandbox',connection:{name:'Runa-Girl8215',scopes:'user.info.basic,video.upload'}};
 const d={kind:'VIDEO',assets:['v'],id:'draft',revision:1};
 const p={verified:true,mode:'sandbox',account:me.connection.name,draftId:d.id,revision:1,transferKey:'ab'.repeat(32),expires:8200};
 assert.equal(canSend(me,d,true,false,p,1000),true);
 for(const change of [{kind:'PHOTO'},{assets:[]},{assets:['v','v']},{id:undefined}])assert.equal(canPrepare(me,{...d,...change},true,false),false);
 for(const change of [{sendGate:null},{mode:'production'},{mediaVerified:false},{connection:null},{connection:{...me.connection,scopes:'user.info.basic'}}])assert.equal(canPrepare({...me,...change},d,true,false),false);
 for(const change of [{revision:2},{verified:false},{draftId:'different'},{account:'other'},{expires:4600},{transferKey:''}])assert.equal(canSend(me,d,true,false,{...p,...change},1000),false);
 assert.equal(canSend(me,d,false,false,p,1000),false);
 assert.equal(canSend(me,d,true,true,p,1000),false);
});
