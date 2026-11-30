import {useState,type FormEvent} from 'react';
import {api,type ArtifactCustody,type Page} from './api';

type Version=ArtifactCustody&{job_id:string;issue_version:number;revision:number;bytes:number;count:number;delete_blockers:string[];policy_expiry_at:string|null};
type Usage={stored_bytes:number;free_bytes:number;limit_bytes:number;orphan_count:number;missing_count:number};
const actions={hold:'Place retention hold',release:'Release retention hold',set_expiry:'Apply configured retention',withdraw:'Withdraw downloads',schedule_delete:'Request physical deletion'};
type Operation=keyof typeof actions;

type Props={path:string;busy:boolean;task:(work:(signal:AbortSignal)=>Promise<void>)=>Promise<void>};

export function MagazineCustody({path,busy,task}:Props){
  const [history,setHistory]=useState<Page<Version>|null>(null);
  const [page,setPage]=useState(1),[usage,setUsage]=useState<Usage|null>(null);
  const [preview,setPreview]=useState<{version:Version;operation:Operation;id:string}|null>(null);
  const [reason,setReason]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');

  function work(run:(signal:AbortSignal)=>Promise<void>){
    void task(async signal=>{
      setError('');setNotice('');
      try{await run(signal);}catch(e){if(!signal.aborted)setError(String(e));}
    });
  }

  function list(target:number){
    work(async signal=>{
      const data=await api<Page<Version>>(`${path}artifact-custody/?page=${target}`,'GET',undefined,signal);
      if(!signal.aborted){setHistory(data);setPage(target);setPreview(null);}
    });
  }

  function confirm(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!preview)return;
    work(async signal=>{
      const {operation,version,id}=preview;
      const updated=await api<Version>(`${path}render-jobs/${version.job_id}/custody/`,'POST',{
        operation,revision:version.revision,request_id:id,reason:reason.trim(),confirmed:true,
      },signal);
      if(!signal.aborted){
        setHistory(previous=>previous&&({...previous,results:previous.results.map(item=>item.job_id===version.job_id?{...item,...updated}:item)}));
        setNotice(`${actions[operation]} confirmed.`);setPreview(null);setReason('');
      }
    });
  }

  return <section className="space-y-3 border-t pt-4" aria-label="Artifact custody">
    <h3>Artifact custody</h3>
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={busy} onClick={()=>list(1)}>Show custody records</button>
      <button type="button" disabled={busy} onClick={()=>work(async signal=>{
        const data=await api<Usage>('artifact-custody/usage/','GET',undefined,signal);if(!signal.aborted)setUsage(data);
      })}>Check storage usage</button>
    </div>
    {usage&&<p>{usage.stored_bytes.toLocaleString()} of {usage.limit_bytes.toLocaleString()} bytes stored · {usage.free_bytes.toLocaleString()} bytes free · {usage.orphan_count} unregistered · {usage.missing_count} missing</p>}
    {error&&<p role="alert" className="error">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {history?.results.length===0&&<p>No custody records for this issue.</p>}
    {history?.results.map(version=>{
      const available:Operation[]=[];
      if(['AVAILABLE','WITHDRAWN','DELETE_PENDING'].includes(version.state))available.push(version.held?'release':'hold');
      if(!version.expires_at&&version.policy_expiry_at&&['AVAILABLE','WITHDRAWN'].includes(version.state))available.push('set_expiry');
      if(version.state==='AVAILABLE')available.push('withdraw');
      if(version.state==='WITHDRAWN'&&!version.delete_blockers.length)available.push('schedule_delete');
      return <article key={version.version_id} className="space-y-2 border-b pb-2">
        <p>Revision {version.issue_version} · <strong>{version.state.replaceAll('_',' ').toLowerCase()}</strong> · {version.count} files{version.held&&' · Held'}</p>
        <p>{version.expires_at?<>Expiry <time dateTime={version.expires_at}>{new Date(version.expires_at).toLocaleString()}</time></>:'No expiry configured'}</p>
        {version.state==='WITHDRAWN'&&version.delete_blockers.length>0&&<ul>{version.delete_blockers.map(blocker=><li key={blocker}>{blocker}</li>)}</ul>}
        <div className="flex flex-wrap gap-2">{available.map(operation=><button key={operation} type="button" disabled={busy} onClick={()=>{
          setPreview({version,operation,id:crypto.randomUUID()});setReason('');
        }}>{actions[operation]}</button>)}</div>
      </article>;
    })}
    {history&&(history.next||history.previous)&&<div className="flex gap-2">
      <button type="button" disabled={busy||!history.previous} onClick={()=>list(page-1)}>Newer custody records</button>
      <button type="button" disabled={busy||!history.next} onClick={()=>list(page+1)}>Older custody records</button>
    </div>}
    {preview&&<form className="panel space-y-2" onSubmit={confirm} aria-label="Confirm custody operation">
      <h4>{actions[preview.operation]}</h4>
      <p>This operation affects {preview.version.count} files ({preview.version.bytes.toLocaleString()} bytes) for revision {preview.version.issue_version}.</p>
      {preview.operation==='withdraw'&&<p>Staff download access will end immediately.</p>}
      {preview.operation==='set_expiry'&&preview.version.policy_expiry_at&&<p>Downloads expire {new Date(preview.version.policy_expiry_at).toLocaleString()}.</p>}
      {preview.operation==='schedule_delete'&&<p>An operator must separately confirm and apply deletion.</p>}
      <label>Reason<textarea minLength={3} maxLength={500} required value={reason} onChange={event=>setReason(event.target.value)}/></label>
      <div className="flex gap-2"><button type="submit" disabled={busy||reason.trim().length<3}>Confirm operation</button>
        <button type="button" disabled={busy} onClick={()=>setPreview(null)}>Cancel</button></div>
    </form>}
  </section>;
}
