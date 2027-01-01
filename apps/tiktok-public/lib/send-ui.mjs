export function sendBlocked(me){return !!me?.deleting||me?.sendGate?.allowed!==true;}

export function canPrepare(me,draft,consent,dirty){
 const scopes=me?.connection?.scopes?.split(',')||[];
 return !sendBlocked(me)&&me.mode==='sandbox'&&me.tiktokEnabled===true&&me.mediaVerified===true&&
  me.connection?.name==='Runa-Girl8215'&&scopes.includes('video.upload')&&scopes.includes('user.info.basic')&&
  draft?.kind==='VIDEO'&&draft.assets?.length===1&&!!draft.id&&Number.isInteger(draft.revision)&&
  consent===true&&dirty===false;
}
export function canSend(me,draft,consent,dirty,prepared,now=Date.now()/1000){
 return canPrepare(me,draft,consent,dirty)&&prepared?.verified===true&&prepared.mode==='sandbox'&&
  prepared.account===me.connection.name&&prepared.draftId===draft.id&&prepared.revision===draft.revision&&
  /^[a-f0-9]{64}$/.test(prepared.transferKey)&&Number.isFinite(prepared.expires)&&prepared.expires>now+3600;
}
