import {createContext,useContext,useEffect,useRef,useState,type FormEvent} from 'react';
import {api,magazineReceipts,receiptDownload,type MagazineBinding,type Page,type Receipt,type RenderArtifact,type RenderJob} from './api';
import {renderStatus} from './MagazineRenderJobs';
import {LoadingStatus} from './WorkspaceControls';

export const PublicationPermissions=createContext({prepare_magazine:false,authorize_magazine:false,release_magazine:false,distribute_magazine:false});
type Edition={id:string;issue_id:string;issue_number:number;issue_version:number;state:'PREPARED'|'REQUESTED'|'AUTHORIZED'|'RELEASED'|'WITHDRAWN'|'SUPERSEDED';supersedes_id:string|null;quarantined:boolean;manifest_sha256:string};
type Decision={id:string;actor_id:string;action:string;reason:string;created_at:string;evidence:Record<string,string>};
type Grant={id:string;recipient_id:string;expires_at:string;revoked_at:string|null};
type Delivery={id:string;grant_id:string;action:string;created_at:string};
type EditionPage=Page<Edition>&{simulation_enabled:boolean};
type Readiness={current_approval:boolean;artifact_integrity:boolean;fixed_page_fit:boolean;audience:string;evidence_references:Record<string,string>;simulation_enabled:boolean};
type Operation='prepare'|'request'|'authorize'|'release'|'withdraw'|'reconcile'|'grant'|'revoke';
const actions:Record<Operation,string>={prepare:'Register publication version',request:'Request authorization',authorize:'Authorize edition',release:'Simulate release',withdraw:'Withdraw edition',reconcile:'Confirm restored authority',grant:'Grant recipient access',revoke:'Revoke recipient access'};
const states:Record<Edition['state'],string>={PREPARED:'Prepared',REQUESTED:'Awaiting authorization',AUTHORIZED:'Authorized',RELEASED:'Released to recipient allowlist',WITHDRAWN:'Withdrawn',SUPERSEDED:'Superseded'};
const evidenceLabels={media_rights:'Media rights reference',privacy:'Privacy review reference',distribution_scope:'Audience scope reference',release_evidence:'Release evidence reference',reconciliation:'Post-snapshot withdrawal reconciliation reference'};
const url=(edition:Edition)=>`issues/${edition.issue_id}/publications/${edition.id}/`;

function Paging<T>({data,page,load,busy}:{data:Page<T>|null;page:number;load:(page:number)=>void;busy:boolean}){
  if(!data?.previous&&!data?.next)return null;
  return <div className="flex flex-wrap gap-2"><button type="button" disabled={busy||!data.previous} onClick={()=>load(page-1)}>Previous page</button>
    <button type="button" disabled={busy||!data.next} onClick={()=>load(page+1)}>Next page</button></div>;
}

export function PublicationWorkspace({issuePath,binding,disabled=false}:{issuePath?:string;binding?:MagazineBinding|null;disabled?:boolean}){
  const permissions=useContext(PublicationPermissions);
  const [versions,setVersions]=useState<EditionPage|null>(null),[page,setPage]=useState(1);
  const [jobs,setJobs]=useState<Page<RenderJob>|null>(null),[jobPage,setJobPage]=useState(1);
  const [selected,setSelected]=useState<Edition|null>(null),[decisions,setDecisions]=useState<Decision[]>([]);
  const [grants,setGrants]=useState<Page<Grant>|null>(null),[grantPage,setGrantPage]=useState(1);
  const [history,setHistory]=useState<Page<Delivery>|null>(null),[historyPage,setHistoryPage]=useState(1);
  const [readiness,setReadiness]=useState<Readiness|null>(null),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [busy,setBusy]=useState(false),[pending,setPending]=useState<{operation:Operation;key:string;target?:string}|null>(null);
  const active=useRef<AbortController|null>(null);
  const renderRequest=useRef<{binding:string;key:string}|null>(null);
  const confirmation=useRef<HTMLFormElement>(null);
  const confirmationTrigger=useRef<HTMLElement|null>(null);
  const versionButton=useRef<HTMLButtonElement>(null);
  useEffect(()=>()=>active.current?.abort(),[]);
  useEffect(()=>{
    if(pending){
      confirmation.current?.querySelector<HTMLElement>('input, textarea')?.focus();
    }else if(confirmationTrigger.current){
      const trigger=confirmationTrigger.current;
      confirmationTrigger.current=null;
      if(trigger.isConnected&&!trigger.matches(':disabled'))trigger.focus();
      else versionButton.current?.focus();
    }
  },[pending]);
  const entitled=Object.values(permissions).some(Boolean);
  if(!entitled)return null;
  const path=issuePath?issuePath+'publications/':'magazine-publications/';

  function work(run:(signal:AbortSignal)=>Promise<void>){
    if(active.current||disabled)return;
    const controller=new AbortController();active.current=controller;setBusy(true);setError('');setNotice('');
    void run(controller.signal).catch(e=>{if(!controller.signal.aborted)setError(String(e));}).finally(()=>{
      if(active.current===controller){active.current=null;if(!controller.signal.aborted)setBusy(false);}
    });
  }
  async function loadVersions(target:number,signal:AbortSignal){const data=await api<EditionPage>(`${path}?page=${target}`,'GET',undefined,signal);setVersions(data);setPage(target);}
  async function loadJobs(target:number,signal:AbortSignal){const data=await api<Page<RenderJob>>(`${path}renders/?page=${target}`,'GET',undefined,signal);setJobs(data);setJobPage(target);}
  async function detail(edition:Edition,signal:AbortSignal){const data=await api<Edition&{history:Decision[]}>(url(edition),'GET',undefined,signal);setSelected(data);setDecisions(data.history);}
  async function recipients(edition:Edition,target:number,signal:AbortSignal){setGrants(await api<Page<Grant>>(url(edition)+`recipients/?page=${target}`,'GET',undefined,signal));setGrantPage(target);}
  async function deliveries(edition:Edition,target:number,signal:AbortSignal){setHistory(await api<Page<Delivery>>(url(edition)+`distribution/?page=${target}`,'GET',undefined,signal));setHistoryPage(target);}
  function start(operation:Operation,target?:string){
    confirmationTrigger.current=document.activeElement instanceof HTMLElement?document.activeElement:null;
    setPending({operation,target,key:crypto.randomUUID()});
  }
  function render(){
    if(!binding)return;
    work(async signal=>{
      const key=JSON.stringify(binding);
      if(renderRequest.current?.binding!==key)renderRequest.current={binding:key,key:crypto.randomUUID()};
      await api(path+'renders/','POST',{...binding,request_id:renderRequest.current.key},signal);
      renderRequest.current=null;await loadJobs(1,signal);setNotice('Publication render queued.');
    });
  }
  function confirm(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!pending)return;
    const form=new FormData(event.currentTarget),{operation,key,target}=pending;
    const body={request_id:key,reason:String(form.get('reason')).trim(),confirmed:true};
    work(async signal=>{
      if(operation==='prepare'){
        const edition=await api<Edition>(path,'POST',{...body,custody_id:target},signal);await detail(edition,signal);
      }else if(selected&&(operation==='grant'||operation==='revoke')){
        await api(url(selected)+'recipients/','POST',{...body,action:operation,account_id:target||form.get('account'),days:operation==='grant'?Number(form.get('days')):7},signal);
        await recipients(selected,1,signal);
      }else if(selected){
        const fields=operation==='request'?Object.keys(evidenceLabels).slice(0,4):operation==='reconcile'?['reconciliation']:[];
        const evidence=Object.fromEntries(fields.map(field=>[field,String(form.get(field)).trim()]));
        await api(url(selected),'POST',{...body,action:operation,evidence},signal);await detail(selected,signal);
      }
      if(versions)await loadVersions(page,signal);
      setReadiness(null);setPending(null);setNotice('Publication operation recorded.');
    });
  }
  return <section className="space-y-4 border-t pt-4" aria-label="Magazine publication">
    {issuePath?<h2>Magazine publication</h2>:<h1>Magazine publications</h1>}
    <div className="flex flex-wrap gap-2">
      <button ref={versionButton} disabled={disabled||busy} onClick={()=>work(signal=>loadVersions(1,signal))}>Show publication versions</button>
      {issuePath&&permissions.prepare_magazine&&<><button disabled={disabled||busy||!binding} onClick={render}>Render publication candidate</button>
        <button disabled={disabled||busy} onClick={()=>work(signal=>loadJobs(1,signal))}>Refresh publication renders</button></>}
    </div>
    {busy&&<LoadingStatus>Checking publication records…</LoadingStatus>}
    {error&&<p className="error" role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {versions&&!versions.simulation_enabled&&<p>Simulated release and recipient delivery are disabled in this environment.</p>}
    {jobs?.results.map(job=><div key={job.id} data-render-job={job.id} className="flex flex-wrap items-center gap-2"><p role="status">Candidate render · Revision {job.issue_version} · {renderStatus[job.state]}</p>
      {job.failure_message&&<span>{job.failure_message}</span>}
      {job.state==='SUCCEEDED'&&job.issue_version===binding?.expected_version&&job.decision_id===binding.decision_id&&
        job.custody?.state==='AVAILABLE'&&!job.custody.expired&&<button disabled={disabled||busy} onClick={()=>start('prepare',job.custody?.version_id)}>Select render for publication</button>}</div>)}
    <Paging data={jobs} page={jobPage} busy={disabled||busy} load={target=>work(signal=>loadJobs(target,signal))}/>
    {versions?.results.length===0&&<p>No publication versions.</p>}
    {versions?.results.map(edition=><div key={edition.id} className="flex flex-wrap items-center gap-2"><span>Issue {edition.issue_number} · Revision {edition.issue_version} · {states[edition.state]}</span>
      <button disabled={disabled||busy} onClick={()=>work(async signal=>{await detail(edition,signal);setReadiness(null);setGrants(null);setHistory(null);setPending(null);})}>Open publication revision {edition.issue_version}</button></div>)}
    <Paging data={versions} page={page} busy={disabled||busy} load={target=>work(signal=>loadVersions(target,signal))}/>
    {selected&&<article className="panel space-y-3">
      <h3>Issue {selected.issue_number} · Revision {selected.issue_version}</h3>
      <p><strong>{states[selected.state]}</strong>{selected.quarantined&&' · Recovery reconciliation required'}{selected.supersedes_id&&' · Correction'}</p>
      <p className="break-all">Manifest SHA-256 <code>{selected.manifest_sha256}</code></p>
      <button disabled={disabled||busy} onClick={()=>work(async signal=>{setReadiness(null);setReadiness(await api<Readiness>(url(selected)+'readiness/','GET',undefined,signal));})}>Check publication readiness</button>
      {readiness&&<div role="status"><p>{readiness.current_approval&&readiness.artifact_integrity&&readiness.fixed_page_fit
        ? 'Current approval, custody integrity and fixed-page fit verified.'
        : 'Publication readiness requires current approval, verified custody and fixed-page fit.'}</p>
        <p>Audience is limited to named accounts.</p><ul className="list-disc pl-5">
          {Object.entries(evidenceLabels).slice(0,4).map(([field,label])=><li key={field} className="break-words">{label} · {readiness.evidence_references[field]||'Pending'}</li>)}</ul></div>}
      {!!decisions.length&&<ol className="space-y-2" aria-label="Publication decisions">{decisions.map(item=><li key={item.id} className="break-words">
        <strong>{item.action}</strong> · {new Date(item.created_at).toLocaleString()} · {item.reason}
        {Object.entries(item.evidence).map(([field,value])=><p key={field}>{evidenceLabels[field as keyof typeof evidenceLabels]||field} {value}</p>)}</li>)}</ol>}
      <div className="flex flex-wrap gap-2">
        {permissions.prepare_magazine&&selected.state==='PREPARED'&&<button disabled={disabled||busy} onClick={()=>start('request')}>{actions.request}</button>}
        {permissions.authorize_magazine&&selected.state==='REQUESTED'&&<button disabled={disabled||busy} onClick={()=>start('authorize')}>{actions.authorize}</button>}
        {permissions.release_magazine&&selected.state==='AUTHORIZED'&&versions?.simulation_enabled&&<button disabled={disabled||busy} onClick={()=>start('release')}>{actions.release}</button>}
        {permissions.release_magazine&&['PREPARED','REQUESTED','AUTHORIZED','RELEASED'].includes(selected.state)&&<button className="danger" disabled={disabled||busy} onClick={()=>start('withdraw')}>{actions.withdraw}</button>}
        {permissions.authorize_magazine&&selected.state==='RELEASED'&&selected.quarantined&&<button disabled={disabled||busy} onClick={()=>start('reconcile')}>{actions.reconcile}</button>}
        {permissions.distribute_magazine&&<><button disabled={disabled||busy} onClick={()=>work(signal=>recipients(selected,1,signal))}>Show recipients</button>
          <button disabled={disabled||busy} onClick={()=>work(signal=>deliveries(selected,1,signal))}>Show distribution history</button>
          {selected.state==='RELEASED'&&!selected.quarantined&&versions?.simulation_enabled&&<button disabled={disabled||busy} onClick={()=>start('grant')}>{actions.grant}</button>}</>}
      </div>
      {grants?.results.map(grant=><p key={grant.id} className="break-all">Account {grant.recipient_id} · {grant.revoked_at?'Revoked':`Expires ${new Date(grant.expires_at).toLocaleString()}`}
        {!grant.revoked_at&&<button className="ml-2 danger" disabled={disabled||busy} onClick={()=>start('revoke',grant.recipient_id)}>Revoke access</button>}</p>)}
      <Paging data={grants} page={grantPage} busy={disabled||busy} load={target=>work(signal=>recipients(selected,target,signal))}/>
      {history?.results.map(item=><p key={item.id}>{item.action} · {new Date(item.created_at).toLocaleString()}</p>)}
      <Paging data={history} page={historyPage} busy={disabled||busy} load={target=>work(signal=>deliveries(selected,target,signal))}/>
    </article>}
    {pending&&<form key={pending.key} ref={confirmation} className="panel space-y-3" aria-label="Confirm publication operation"
      onSubmit={confirm} onKeyDown={event=>{if(event.key==='Escape'&&!busy){event.preventDefault();setPending(null);}}}>
      <h3>{actions[pending.operation]}</h3>
      {pending.operation==='authorize'&&<p>Confirm you independently reviewed the media rights, privacy, distribution scope and release evidence.</p>}
      {pending.operation==='release'&&<p>This enables simulated delivery to explicitly granted accounts. A correction supersedes its preceding released edition.</p>}
      {pending.operation==='withdraw'&&<p>New downloads will stop. Copies already downloaded remain with recipients.</p>}
      {pending.operation==='revoke'&&<p>This account will lose access to new downloads for this edition.</p>}
      {pending.operation==='request'&&Object.entries(evidenceLabels).slice(0,4).map(([field,label])=><label key={field}>{label}<input name={field} minLength={3} maxLength={300} required/></label>)}
      {pending.operation==='reconcile'&&<label>{evidenceLabels.reconciliation}<input name="reconciliation" minLength={3} maxLength={300} required/></label>}
      {pending.operation==='grant'&&<><label>Authorized recipient account UUID<input name="account" minLength={36} maxLength={36} required/></label><label>Access days<input name="days" type="number" min={1} max={30} defaultValue={7} required/></label></>}
      <label>Reason<textarea name="reason" minLength={3} maxLength={500} required/></label>
      <div className="flex flex-wrap gap-2"><button type="submit" className={['withdraw','revoke'].includes(pending.operation)?'danger':'primary'} disabled={disabled||busy}>Confirm publication operation</button><button type="button" disabled={busy} onClick={()=>setPending(null)}>Cancel</button></div>
    </form>}
  </section>;
}

export function ReceivedEditions(){
  const [data,setData]=useState<Page<Receipt>|null>(null),[page,setPage]=useState(1),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const active=useRef<AbortController|null>(null);
  useEffect(()=>()=>active.current?.abort(),[]);
  function work(action:(signal:AbortSignal)=>Promise<void>){
    if(active.current)return;const controller=new AbortController();active.current=controller;setBusy(true);setError('');setNotice('');
    void action(controller.signal).catch(e=>{if(!controller.signal.aborted)setError(String(e));}).finally(()=>{active.current=null;if(!controller.signal.aborted)setBusy(false);});
  }
  function load(target:number){work(async signal=>{setData(await magazineReceipts(target,signal));setPage(target);});}
  function download(receipt:Receipt,file:RenderArtifact){work(async signal=>{
    const blob=await receiptDownload(receipt,file,signal);if(signal.aborted)return;
    const link=document.createElement('a'),object=URL.createObjectURL(blob);
    link.href=object;link.download=`mukyakazze-${receipt.issue_number}-v${receipt.issue_version}-${file.name}`;
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(object),1000);
    setNotice(`Verified ${file.name} download started.`);
  });}
  return <section className="panel space-y-3"><h1>Received editions</h1><button disabled={busy} onClick={()=>load(1)}>Check received editions</button>
    {busy&&<p role="status">Checking publication access and verifying any requested download.</p>}
    {notice&&<p role="status">{notice}</p>}
    {error&&<p role="alert" className="error">{error}</p>}{data?.count===0&&<p>No editions are available for your account.</p>}
    {data?.results.map(receipt=><article key={receipt.id} className="border-t pt-2 space-y-2"><h2>Issue {receipt.issue_number} · Revision {receipt.issue_version}</h2>
      <p>Access expires {new Date(receipt.expires_at).toLocaleString()}</p><div className="flex flex-wrap gap-2">{receipt.files.map(file=><button key={file.name} disabled={busy} onClick={()=>download(receipt,file)}>Download {file.name}</button>)}</div></article>)}
    <Paging data={data} page={page} busy={busy} load={load}/></section>;
}
