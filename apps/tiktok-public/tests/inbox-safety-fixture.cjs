const fs=require('node:fs');const assert=require('node:assert/strict');const {webcrypto,createHash}=require('node:crypto');
const {Miniflare,Response:MR}=require(require.resolve('miniflare',{paths:[require.resolve('wrangler/package.json')]}));const {build}=require(require.resolve('esbuild',{paths:[require.resolve('vite/package.json')]}));
async function inboxFixture(scenario='normal'){
 const bytes=Buffer.alloc(100);bytes.write('ftyp',4);const sha=createHash('sha256').update(bytes).digest('hex');let calls=0,pulls=0;
 const code=await build({stdin:{contents:"import {handle} from './lib/server';import {safetyContext} from './lib/send-safety';import {env} from 'cloudflare:workers';export default {async fetch(r){if(new URL(r.url).pathname==='/__test/keys')return Response.json(await safetyContext(env,'isolated-owner','synthetic-open'));return handle(r,new URL(r.url).pathname.slice(5).split('/'))}}",resolveDir:process.cwd(),sourcefile:'inbox-test.ts'},bundle:true,write:false,format:'esm',external:['cloudflare:workers'],plugins:[{name:'synthetic-fixture',setup(b){b.onLoad({filter:/chatgpt-auth\.ts$/},()=>({contents:'export async function getChatGPTUser(){return {userId:"isolated-owner",displayName:"Synthetic"}}',loader:'ts'}));b.onLoad({filter:/lib\/server\.ts$/},()=>({contents:fs.readFileSync('lib/server.ts','utf8').replaceAll('2971884','100').replace('2e200e8634de51bf1ae2116dce07d39e4914351596b4b22e9b615cf6bf1a98ee',sha),loader:'ts'}));}}]});
 let script=code.outputFiles[0].text;if(['transport','timeout','abort'].includes(scenario))script=`const realFetch=globalThis.fetch;globalThis.fetch=(u,o)=>{if(String(u).startsWith('https://open.tiktokapis.com/')){const e=new Error('canary-private-exception');e.name=${JSON.stringify(scenario==='timeout'?'TimeoutError':scenario==='abort'?'AbortError':'TypeError')};return Promise.reject(e)}return realFetch(u,o)};\n`+script;
 const mf=new Miniflare({modules:true,script,compatibilityDate:'2026-05-15',compatibilityFlags:['nodejs_compat'],d1Databases:['DB'],r2Buckets:['BUCKET'],bindings:{SITE_ORIGIN:'http://localhost',TIKTOK_ENABLED:'true',TIKTOK_CLIENT_KEY:'synthetic',TIKTOK_CLIENT_SECRET:'synthetic',TOKEN_ENCRYPTION_KEY:'11'.repeat(32),TIKTOK_MODE:'sandbox',MEDIA_DOMAIN_VERIFIED:'true'},outboundService:async r=>{
  const u=new URL(r.url);if(u.origin==='http://localhost'&&u.pathname.startsWith('/api/media/pull/')){pulls++;return new MR(bytes)}
  assert.equal(u.hostname,'open.tiktokapis.com');
  if(u.pathname==='/v2/post/publish/status/fetch/'){
   assert.equal(r.method,'POST');
   assert.deepEqual(await r.json(),{publish_id:'synthetic-publish'});
   return MR.json({data:{status:'SEND_TO_USER_INBOX'},error:{code:'ok'}});
  }
  assert.equal(u.pathname,'/v2/post/publish/inbox/video/init/');assert.equal(r.method,'POST');calls++;
  return scenario==='bad-json'?new MR('canary-private-body'):new MR(JSON.stringify({data:{publish_id:'synthetic-publish'},error:{code:'ok'}}),{status:scenario==='redirect'?302:200,headers:scenario==='redirect'?{Location:'https://forbidden.invalid/'}:{}});
 }});
 try{
 const db=await mf.getD1Database('DB');for(const file of ['drizzle/0000_clammy_captain_america.sql','drizzle/0001_send_safety.sql','drizzle/0002_maintenance_safety.sql'])for(const q of fs.readFileSync(file,'utf8').split('--> statement-breakpoint').filter(q=>q.trim()))await db.prepare(q).run();
 const now=Math.floor(Date.now()/1000),owner='isolated-owner',open='synthetic-open';const iv=new Uint8Array(12),key=await webcrypto.subtle.importKey('raw',new Uint8Array(32).fill(17),'AES-GCM',false,['encrypt']);const encrypted=await webcrypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:new TextEncoder().encode(owner)},key,new TextEncoder().encode(JSON.stringify({access_token:'synthetic-token',refresh_token:'synthetic-refresh'})));const secret=Buffer.concat([Buffer.from(iv),Buffer.from(encrypted)]).toString('base64');
 await db.prepare('INSERT INTO profiles(owner,accepted) VALUES(?,?)').bind(owner,now).run();await db.prepare('INSERT INTO connections(owner,open_id,secret,name,avatar,scopes,expires) VALUES(?,?,?,?,?,?,?)').bind(owner,open,secret,'Runa-Girl8215','','user.info.basic,video.upload',now+7200).run();await db.prepare('INSERT INTO assets VALUES(?,?,?,?,?,?)').bind('asset',owner,100,'video/mp4',1,now).run();await db.prepare('INSERT INTO drafts VALUES(?,?,?,?,?)').bind('draft',owner,JSON.stringify({kind:'VIDEO',title:'',description:'',assets:['asset'],cover:0,aigc:false}),1,now).run();
 const context=await(await mf.dispatchFetch('http://localhost/__test/keys')).json();
 const transferKey='aa'.repeat(32);const leaseHash=createHash('sha256').update(transferKey).digest('hex');await db.prepare('INSERT INTO leases VALUES(?,?,?,?,?)').bind(leaseHash,owner,'asset','ready:'+JSON.stringify(['draft',1,open]),now+7200).run();
 const bucket=await mf.getR2Bucket('BUCKET');await bucket.put(owner+'/asset',bytes);
 async function approve(){await db.prepare("INSERT OR REPLACE INTO send_control VALUES('sandbox',?,0,1)").bind(context.appScope).run();await db.prepare("INSERT INTO send_grants(grant_id,environment,app_scope,owner_key,account_key,key_version,media_sha256,approval_ref,state,issued_at,expires_at) VALUES(?,'sandbox',?,?,?,1,?,'synthetic-approval','AVAILABLE',?,?)").bind(crypto.randomUUID(),context.appScope,context.ownerKey,context.accountKey,sha,now-1,now+86400).run();}
 const payload={draftId:'draft',revision:1,consent:true,requestKey:'once',transferKey,confirmSend:true};
 const request=(path,method='GET',body)=>mf.dispatchFetch('http://localhost/api/'+path,{method,headers:{Origin:'http://localhost',...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
 return {mf,db,context,bucket,payload,request,approve,calls:()=>calls,pulls:()=>pulls,dispose:()=>mf.dispose()};
 }catch(e){await mf.dispose();throw e;}
}
module.exports={inboxFixture};
