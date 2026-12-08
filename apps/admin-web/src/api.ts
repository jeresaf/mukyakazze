export type User={id:string;email:string;display_name:string;is_active:boolean;roles:string[];date_joined:string;session_version:number};
export type Security={mode:'off'|'enroll'|'enforced';stage:'challenge'|'enrollment'|'recovery_pending'|'recovery_approved'|null;strong:boolean;enrolled:boolean;step_up:boolean};
export type Session={user:User|null;csrf_token:string;security:Security;permissions:{event_publication?:boolean;public_magazine?:boolean;manage_accounts:boolean;view_audit:boolean;view_categories:boolean;manage_categories:boolean;view_directory:boolean;manage_directory:boolean;view_private_contacts:boolean;view_media:boolean;manage_media:boolean;view_events:boolean;create_events:boolean;review_events:boolean;manage_events:boolean;view_issues:boolean;manage_issues:boolean;manage_custody:boolean;prepare_magazine:boolean;authorize_magazine:boolean;release_magazine:boolean;distribute_magazine:boolean;magazine_receipts:boolean}};
export type Page<T>={count:number;next:string|null;previous:string|null;results:T[]};
export type Audit={id:string;actor_id:string|null;action:string;target_id:string|null;created_at:string;details:Record<string,unknown>};
let token='';
export async function api<T>(path:string,method='GET',body?:unknown,signal?:AbortSignal):Promise<T>{
  const res=await fetch('/api/v1/admin/'+path,{method,signal,credentials:'same-origin',headers:{'Accept':'application/json',...(method!=='GET'?{...(body instanceof FormData?{}:{'Content-Type':'application/json'}),'X-CSRFToken':token}:{})},...(body!==undefined?{body:body instanceof FormData?body:JSON.stringify(body)}:{})});
  if(res.status===204)return undefined as T;
  const data=await res.json().catch(()=>null);
  if(!res.ok){const msg=data?.message||'Request failed';const fields=data?.fields;throw new Error(`${msg}${fields?' '+JSON.stringify(fields):''}`);}
  if(data?.csrf_token)token=data.csrf_token;
  return data as T;
}

export type MagazineBinding={expected_version:number;fingerprint:string;decision_id:string};
export type MagazineFormat='bundle'|'html';
const sha256Pattern=/^[0-9a-f]{64}$/;

// All bytes must match the server's digest and the previewed snapshot before
// exposing an attachment to the user. A digest is not publishing authority.
export async function magazineDownload(path:string,binding:MagazineBinding,format:MagazineFormat,expectedSnapshot:string,signal?:AbortSignal):Promise<{blob:Blob;digest:string}>{
  if(!globalThis.crypto?.subtle)throw new Error('A secure HTTPS or localhost session is required for verified downloads.');
  const response=await fetch('/api/v1/admin/'+path,{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{'Content-Type':'application/json','X-CSRFToken':token,'Accept':'application/json'},body:JSON.stringify({...binding,format})});
  if(!response.ok){await response.body?.cancel();throw new Error(response.status===409?'Approval or content changed, or export limits were exceeded. Refresh approval before retrying.':`Magazine download refused (${response.status}).`);}
  const mime=format==='bundle'?'application/zip':'text/html';
  const digest=response.headers.get(format==='bundle'?'X-Bundle-SHA256':'X-HTML-SHA256')??'';
  const blob=await verifyMagazineResponse(response,mime,digest,expectedSnapshot,(format==='bundle'?74:32)*1024*1024);
  return {blob,digest};
}

export type RenderArtifact={name:string;mime:string;size:number;sha256:string};
export type ArtifactCustody={version_id:string;state:'AVAILABLE'|'WITHDRAWN'|'DELETE_PENDING'|'DELETING'|'DELETED';expires_at:string|null;held:boolean;expired:boolean};
export type RenderJob={
  id:string;issue_version:number;decision_id:string;fingerprint:string;snapshot_sha256:string;
  state:'QUEUED'|'RUNNING'|'SUCCEEDED'|'FAILED'|'EXPIRED';created_at:string;
  failure_message:string;artifacts:RenderArtifact[];page_count:number|null;
  custody?:ArtifactCustody|null;
};

export async function renderArtifactDownload(path:string,job:RenderJob,artifact:RenderArtifact,signal:AbortSignal){
  if(!globalThis.crypto?.subtle)throw new Error('A secure HTTPS or localhost session is required for verified downloads.');
  if(!Number.isSafeInteger(artifact.size)||artifact.size<1||artifact.size>256*1024*1024)throw new Error('Invalid artifact size.');
  const response=await fetch('/api/v1/admin/'+path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal,headers:{Accept:'application/json'}});
  if(!response.ok){await response.body?.cancel();throw new Error(response.status===409?'Approval changed or the artifact failed verification. Check the current approval.':`Artifact download refused (${response.status}).`);}
  if(response.headers.get('X-Artifact-SHA256')!==artifact.sha256){await response.body?.cancel();throw new Error('Artifact response does not match the job.');}
  return verifyMagazineResponse(response,artifact.mime,artifact.sha256,job.snapshot_sha256,artifact.size,artifact.size);
}

async function verifyMagazineResponse(response:Response,mime:string,digest:string,expectedSnapshot:string,limit:number,exactSize?:number,bindingHeader='X-Snapshot-SHA256'){
  const snapshot=response.headers.get(bindingHeader);
  const length=response.headers.get('Content-Length');
  if(response.headers.get('Content-Type')?.split(';')[0]!==mime||!sha256Pattern.test(digest)||(bindingHeader==='X-Snapshot-SHA256'&&!sha256Pattern.test(expectedSnapshot))||snapshot!==expectedSnapshot||!response.body||(length!==null&&(!/^\d+$/.test(length)||Number(length)>limit))){await response.body?.cancel();throw new Error('Magazine response does not match the verified edition.');}
  const reader=response.body.getReader();
  const chunks:Uint8Array<ArrayBuffer>[]=[];let total=0;
  try{
    while(true){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>limit)throw new Error('Magazine download exceeds the size limit.');chunks.push(new Uint8Array(value));}
    if(!total)throw new Error('Empty magazine download.');
    if(exactSize!==undefined&&total!==exactSize)throw new Error('Magazine download size does not match the job.');
    const blob=new Blob(chunks,{type:mime});
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('');
    if(hash!==digest)throw new Error('Magazine download integrity check failed.');
    return blob;
  }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}

export type Receipt={id:string;version_id:string;issue_number:number;issue_version:number;expires_at:string;files:RenderArtifact[]};

const receiptsPath='/api/v1/magazine-receipts/';
export async function magazineReceipts(page:number,signal?:AbortSignal):Promise<Page<Receipt>>{
  const response=await fetch(`${receiptsPath}?page=${page}`,{credentials:'same-origin',cache:'no-store',redirect:'error',signal});
  if(!response.ok)throw new Error('Received editions are unavailable.');
  return response.json();
}

export async function receiptDownload(receipt:Receipt,file:RenderArtifact,signal?:AbortSignal){
  if(!crypto.subtle||!Number.isSafeInteger(file.size)||file.size<1||file.size>64*1024*1024)throw new Error('Cannot verify this download.');
  const response=await fetch(`${receiptsPath}${encodeURIComponent(receipt.id)}/artifacts/${encodeURIComponent(file.name)}/`,
    {credentials:'same-origin',cache:'no-store',redirect:'error',signal});
  if(!response.ok||response.headers.get('X-Artifact-SHA256')!==file.sha256){await response.body?.cancel();throw new Error(response.status===429?'Download limit reached. Try again shortly.':'This edition download is unavailable.');}
  return verifyMagazineResponse(response,file.mime,file.sha256,receipt.version_id,file.size,file.size,'X-Publication-Version');
}
