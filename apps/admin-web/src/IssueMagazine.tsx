import {useEffect,useRef,useState} from 'react';
import {api,magazineDownload,type MagazineBinding,type MagazineFormat} from './api';
import {MagazineRenderJobs} from './MagazineRenderJobs';
import {MagazineCustody} from './MagazineCustody';
import {PublicationWorkspace} from './PublicationWorkspace';

type Approval={version:number;state:string;ready:boolean;fingerprint:string;decision_id:string|null};
type Pick={occurrence_id:string;rank:number|null;title:string;why_go:string;editorial_date:string;venue:{name:string};curator_playing:boolean;paid_feature:boolean};
type Snapshot={sha256:string;snapshot:{schema:string;purpose:string;issue:{id:string;number:number;version:number;week_start:string;week_end:string};approval:{fingerprint:string;decision_id:string};cover:{name:string};picks:{title:string;byline:string;intro:string;occurrence_ids:string[]};events:Pick[];night_grid:{day:string;placements:unknown[]};feature:{title:string};coming_up:unknown[];media:unknown[]}};
type Receipt={filename:string;sha256:string;snapshot_sha256:string};
const isDigest=(s:string)=>/^[0-9a-f]{64}$/.test(s);
function saveFile(blob:Blob,filename:string){
 const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=filename;
 document.body.appendChild(link);try{link.click();}finally{link.remove();window.setTimeout(()=>URL.revokeObjectURL(url),30000);}
}

export function IssueMagazine({id,number,version,canManage,canManageCustody,onBusyChange}:{id:string;number:number;version:number;canManage:boolean;canManageCustody:boolean;onBusyChange:(value:boolean)=>void}){
 const [approval,setApproval]=useState<Approval|null>(null),[preview,setPreview]=useState<Snapshot|null>(null),[receipt,setReceipt]=useState<Receipt|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const active=useRef<AbortController|null>(null);
 const path=`issues/${id}/`;
 useEffect(()=>()=>{active.current?.abort();active.current=null;onBusyChange(false);},[id,version,onBusyChange]);
 async function task(work:(signal:AbortSignal)=>Promise<void>){
  if(active.current)return;
  const controller=new AbortController();active.current=controller;setBusy(true);onBusyChange(true);setError('');setNotice('');
  try{await work(controller.signal);}catch(e){if(!controller.signal.aborted){setApproval(null);setPreview(null);setError(String(e));}}finally{if(active.current===controller){active.current=null;setBusy(false);onBusyChange(false);}}
 }
 function refresh(){void task(async signal=>{setApproval(null);setPreview(null);setReceipt(null);const result=await api<Approval>(path+'review/');if(!signal.aborted)setApproval(result);});}
 const binding:MagazineBinding|null=canManage&&approval?.state==='APPROVED'&&approval.ready&&approval.version===version&&approval.decision_id&&isDigest(approval.fingerprint)?{expected_version:version,fingerprint:approval.fingerprint,decision_id:approval.decision_id}:null;
 function compile(){if(!binding)return;void task(async signal=>{
  setPreview(null);setReceipt(null);
  const result=await api<Snapshot>(path+'compile/','POST',{...binding,format:'snapshot'});
  const doc=result.snapshot;
  if(!isDigest(result.sha256)||doc.schema!=='mukyakazze.magazine.snapshot/1'||doc.purpose!=='INTERNAL_EDITORIAL_PREVIEW'||doc.issue.id!==id||doc.issue.version!==version||doc.issue.number!==number||doc.approval.decision_id!==binding.decision_id||doc.approval.fingerprint!==binding.fingerprint||doc.picks.occurrence_ids.length!==7||!doc.picks.occurrence_ids.every((key,index)=>doc.events.some(e=>e.occurrence_id===key&&e.rank===index+1)))throw new Error('Snapshot does not match this approved edition.');
  if(!signal.aborted){setPreview(result);setNotice('Approved content compiled for internal review.');}
 });}
 function download(format:MagazineFormat){if(!binding||!preview)return;void task(async signal=>{
  const {blob,digest}=await magazineDownload(path+'compile/',binding,format,preview.sha256,signal);
  if(signal.aborted)return;
  const filename=`mukyakazze-${number}-v${version}-internal.${format==='bundle'?'zip':'html'}`;
  saveFile(blob,filename);if(format==='bundle')setReceipt({filename,sha256:digest,snapshot_sha256:preview.sha256});
  setNotice('Verified '+(format==='bundle'?'bundle':'HTML preview')+' download started. Keep the files private.');
 });}
 return <section className="panel space-y-4"><h2>Magazine preview &amp; exports</h2><p className="muted">Preview actions are internal. Publication requires a separate render and independent authorization.</p>
 <button type="button" disabled={busy} onClick={refresh}>Check current approval</button>
 {approval&&<p role="status"><strong>{approval.state}</strong> · Revision {approval.version}</p>}
 {approval&&!binding&&<p>Compilation is unavailable. Refresh the issue if its revision changed, or return to Approval to resolve blockers and obtain independent approval.</p>}
 {!canManage&&<p>Editorial management and media permissions are required to compile an edition.</p>}
 <button type="button" className="primary" disabled={!binding||busy} onClick={compile}>Compile approved preview</button>
 {busy&&<p role="status">Working…</p>}{error&&<p role="alert" className="error">{error}</p>}{notice&&<p role="status">{notice}</p>}
 {preview&&<div className="space-y-4"><h3>Compiled edition {preview.snapshot.issue.number}</h3><p>{preview.snapshot.issue.week_start} – {preview.snapshot.issue.week_end} · Revision {version}</p><p className="break-all">Snapshot SHA-256: <code>{preview.sha256}</code></p>
 <div className="issue-summary-grid"><div><span>Weekly events</span><strong>{preview.snapshot.events.length}</strong></div><div><span>Night Grid placements</span><strong>{preview.snapshot.night_grid.placements.length}</strong></div><div><span>Upcoming teasers (unverified)</span><strong>{preview.snapshot.coming_up.length}</strong></div><div><span>Media assets</span><strong>{preview.snapshot.media.length}</strong></div></div>
 <p>Cover: {preview.snapshot.cover.name} · Feature: {preview.snapshot.feature.title}</p><h3>{preview.snapshot.picks.title}</h3><p>{preview.snapshot.picks.byline}</p><p className="break-words">{preview.snapshot.picks.intro}</p>
 <ol className="space-y-2">{preview.snapshot.picks.occurrence_ids.map(key=>{const e=preview.snapshot.events.find(x=>x.occurrence_id===key)!;return <li key={key} className="border-b pb-2 break-words"><strong>{e.rank}. {e.title}</strong> · {e.editorial_date} · {e.venue.name}<p>{e.why_go}</p>{e.curator_playing&&<span>Curator involved. </span>}{e.paid_feature&&<span>Paid feature.</span>}</li>;})}</ol>
 <div className="flex flex-wrap gap-2"><button type="button" disabled={!binding||busy} onClick={()=>download('html')}>Download HTML preview</button><button type="button" disabled={!binding||busy} onClick={()=>download('bundle')}>Download verified ZIP bundle</button></div>
 <p>Open the downloaded HTML locally to see the magazine layout. Use a rendering job to qualify fixed-page fit and generate PDF, PNG and caption files.</p></div>}
 {receipt&&<div className="space-y-2"><h3>Bundle integrity receipt</h3><p className="break-all">{receipt.filename} · SHA-256: <code>{receipt.sha256}</code></p><button type="button" disabled={busy} onClick={()=>saveFile(new Blob([JSON.stringify({...receipt,purpose:'INTERNAL_EDITORIAL_PREVIEW'},null,2)+'\n'],{type:'application/json'}),receipt.filename+'.receipt.json')}>Download integrity receipt</button><p>Retain the ZIP and receipt in protected custody. A previously downloaded copy is not revoked by changes to the issue.</p></div>}
 {canManage&&<MagazineRenderJobs key={id} path={path+'render-jobs/'} binding={binding} busy={busy} task={task} saveFile={saveFile}/>}
 {canManageCustody&&<MagazineCustody path={path} busy={busy} task={task}/>}
 <PublicationWorkspace issuePath={path} binding={binding} disabled={busy}/>
 </section>;
}
