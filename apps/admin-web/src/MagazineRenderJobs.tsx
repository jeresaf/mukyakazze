import {useEffect,useRef,useState} from 'react';
import {api,renderArtifactDownload,type MagazineBinding,type Page,type RenderArtifact,type RenderJob} from './api';
import {LoadingStatus} from './WorkspaceControls';

export const renderStatus:Record<RenderJob['state'],string>={
  QUEUED:'Queued',RUNNING:'Rendering',SUCCEEDED:'Rendered',FAILED:'Failed',EXPIRED:'Expired',
};

type Props={
  path:string;binding:MagazineBinding|null;busy:boolean;
  task:(work:(signal:AbortSignal)=>Promise<void>)=>Promise<void>;
  saveFile:(blob:Blob,filename:string)=>void;
};

export function MagazineRenderJobs({path,binding,busy,task,saveFile}:Props){
  const [history,setHistory]=useState<Page<RenderJob>|null>(null);
  const [loading,setLoading]=useState(true);
  const [historyError,setHistoryError]=useState(false);
  const [page,setPage]=useState(1),[refresh,setRefresh]=useState(0);
  const [error,setError]=useState(''),[notice,setNotice]=useState('');
  const request=useRef<{revision:string;id:string}|null>(null);

  useEffect(()=>{
    const controller=new AbortController();
    let timer:ReturnType<typeof setTimeout>|undefined;
    setLoading(true);
    setHistoryError(false);
    async function readHistory(){
      try{
        const result=await api<Page<RenderJob>>(`${path}?page=${page}`,'GET',undefined,controller.signal);
        if(controller.signal.aborted)return;
        setHistory(result);
        setHistoryError(false);
        if(result.results.some(job=>job.state==='QUEUED'||job.state==='RUNNING'))timer=setTimeout(()=>void readHistory(),3000);
      }catch{
        if(!controller.signal.aborted){setHistory(null);setHistoryError(true);}
      }finally{
        if(!controller.signal.aborted)setLoading(false);
      }
    }
    void readHistory();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[path,page,refresh]);

  function action(work:(signal:AbortSignal)=>Promise<void>){
    void task(async signal=>{
      setError('');setNotice('');
      try{await work(signal);}catch(e){if(!signal.aborted)setError(String(e));}
    });
  }

  function submit(){
    if(!binding)return;
    action(async signal=>{
      if(!globalThis.crypto?.randomUUID)throw new Error('A secure HTTPS or localhost session is required to request a render.');
      const revision=`${binding.expected_version}:${binding.decision_id}:${binding.fingerprint}`;
      if(request.current?.revision!==revision)request.current={revision,id:crypto.randomUUID()};
      const job=await api<RenderJob>(path,'POST',{...binding,request_id:request.current.id},signal);
      if(signal.aborted)return;
      request.current=null;
      setHistory(previous=>page===1&&previous?{...previous,results:[job,...previous.results.filter(row=>row.id!==job.id)].slice(0,25)}:previous);
      setPage(1);setRefresh(value=>value+1);setNotice('Render request accepted.');
    });
  }

  function download(job:RenderJob,artifact:RenderArtifact){
    action(async signal=>{
      const blob=await renderArtifactDownload(`${path}${job.id}/artifacts/${encodeURIComponent(artifact.name)}/`,job,artifact,signal);
      if(!signal.aborted){saveFile(blob,artifact.name);setNotice(`Verified ${artifact.name} download started.`);}
    });
  }

  return <section className="space-y-3 border-t pt-4" aria-label="Rendering jobs">
    <h3>Rendering jobs</h3>
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={busy||!binding||!history} onClick={submit}>Request PDF, PNG and caption</button>
      <button type="button" disabled={busy} onClick={()=>setRefresh(value=>value+1)}>Refresh job history</button>
    </div>
    {error&&<p role="alert" className="error">{error}</p>}
    {notice&&<p role="status">{notice}</p>}
    {loading&&<LoadingStatus>Loading render history…</LoadingStatus>}
    {historyError&&<p role="alert" className="error">Job history is unavailable. Refresh to retry.</p>}
    {history?.results.length===0&&<p className="muted">No rendering jobs for this issue.</p>}
    {history?.results.map(job=>{
      const current=binding?.expected_version===job.issue_version&&binding.decision_id===job.decision_id&&binding.fingerprint===job.fingerprint;
      return <article key={job.id} className="space-y-2 border-b pb-2">
        <p role="status"><strong>{renderStatus[job.state]}</strong> · Revision {job.issue_version} · <time dateTime={job.created_at}>{new Date(job.created_at).toLocaleString()}</time></p>
        {job.failure_message&&<p>{job.failure_message}</p>}
        {job.custody&&<p>{job.custody.state==='AVAILABLE'?(job.custody.expired?'Downloads expired':'Files retained'):job.custody.state.replaceAll('_',' ').toLowerCase()}
          {job.custody.expires_at&&<> · Expiry <time dateTime={job.custody.expires_at}>{new Date(job.custody.expires_at).toLocaleString()}</time></>}
          {job.custody.held&&' · Retention hold'}</p>}
        {job.state==='SUCCEEDED'&&<p>{job.page_count} pages{!current&&' · Check the current approval to enable available downloads.'}</p>}
        {current&&job.artifacts.length>0&&<div className="flex flex-wrap gap-2">{job.artifacts.map(file=><button key={file.name} type="button" disabled={busy} onClick={()=>download(job,file)}>Download {file.name}</button>)}</div>}
      </article>;
    })}
    {history&&(history.next||history.previous)&&<div className="flex gap-2">
      <button type="button" disabled={!history.previous||busy} onClick={()=>setPage(value=>value-1)}>Newer jobs</button>
      <button type="button" disabled={!history.next||busy} onClick={()=>setPage(value=>value+1)}>Older jobs</button>
    </div>}
  </section>;
}
