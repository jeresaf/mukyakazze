import {downloadWorkbook} from './downloadWorkbook';
import {LoadingStatus, TableScroll} from './WorkspaceControls';
import {useEffect,useRef,useState,type FormEvent} from 'react';
import {api} from './api';
type Preview={sha256:string;mock:boolean;rows:{row:number;title:string;date:string;venue:string;errors:string[];warnings:string[];actual_start:string|null;actual_end:string|null;price_type:string|null;amount_ugx:number|null}[];ready:number;can_commit:boolean;token:string};
export function EventWorkbooks(){
 const [file,setFile]=useState<File|null>(null),[preview,setPreview]=useState<Preview|null>(null),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[from,setFrom]=useState(''),[to,setTo]=useState('');
 const [exportError,setExportError]=useState('');
 const previewButton=useRef<HTMLButtonElement>(null);
 const downloadButton=useRef<HTMLButtonElement>(null);
 const endDate=useRef<HTMLInputElement>(null);
 const focusAfterRequest=useRef<HTMLButtonElement|null>(null);
 useEffect(()=>{
   if(busy)return;
   // A disabled button loses focus. Leave any subsequent navigation alone.
   if(document.activeElement===document.body)focusAfterRequest.current?.focus();
   focusAfterRequest.current=null;
 },[busy,error,exportError]);
 async function send(mode:'preview'|'commit'){if(!file)return;setBusy(true);setError('');setNotice('');try{const body=new FormData();body.append('file',file);body.append('mode',mode);if(mode==='preview'){setPreview(null);setConfirmed(false);setPreview(await api<Preview>('events/workbook/import/','POST',body));}else{if(!preview||!confirmed)return;body.append('token',preview.token);body.append('confirm','yes');const result=await api<{created:number}>('events/workbook/import/','POST',body);setNotice(`${result.created} event drafts imported.`);setPreview(null);setConfirmed(false);}}catch(e){focusAfterRequest.current=previewButton.current;setError(String(e));if(mode==='commit'){setPreview(null);setConfirmed(false);}}finally{setBusy(false);}}
 const [exportNotice,setExportNotice]=useState('');
 const rangeError='The end date must be on or after the start date.';
 function clearExportFeedback(){
   setExportError('');
   setExportNotice('');
 }
 async function download(e:FormEvent){e.preventDefault();clearExportFeedback();if(from&&to&&from>to){setExportError(rangeError);endDate.current?.focus();return;}const restoreFocus=document.activeElement===downloadButton.current;setBusy(true);try{const params=new URLSearchParams();if(from)params.set('from',from);if(to)params.set('to',to);const r=await fetch('/api/v1/admin/events/workbook/export/?'+params,{credentials:'same-origin',cache:'no-store'});if(!r.ok)throw new Error('Export failed. Check permissions and date range.');await downloadWorkbook(r,'mukyakazze-event-report.xlsx');if(restoreFocus)focusAfterRequest.current=downloadButton.current;setExportNotice('Excel report download started.');}catch(e){focusAfterRequest.current=downloadButton.current;setExportError(String(e));}finally{setBusy(false);}}
 return <><h1>Excel import &amp; export</h1>{error&&<p id="workbook-error" className="error" role="alert">{error}</p>}{busy&&<LoadingStatus>Processing workbook request…</LoadingStatus>}{notice&&<p role="status">{notice}</p>}<section className="panel space-y-4"><h2>Import original Events worksheet</h2><p id="workbook-help" className="muted">XLSX only, up to 5 MiB and 500 data rows. Register matching categories, venues, areas and promoters first. Imports create drafts, never verification. Mock-labelled workbooks cannot be committed. Dates and clock times follow the legacy after-midnight convention.</p>
 <label>Workbook<input type="file" accept=".xlsx" aria-describedby={error?'workbook-help workbook-error':'workbook-help'} disabled={busy} onChange={e=>{setFile(e.target.files?.[0]||null);setPreview(null);setConfirmed(false);setError('');setNotice('');}}/></label>
 <button ref={previewButton} aria-describedby={error?'workbook-error':undefined} className="primary" disabled={!file||busy} onClick={()=>void send('preview')}>{busy?'Working…':'Preview workbook'}</button>
 {preview&&<><p role="status">{preview.ready} of {preview.rows.length} rows ready.</p>{preview.mock&&<p className="error">Mock or fictional label detected. Import blocked.</p>}<TableScroll label="Workbook row validation"><table><caption className="sr-only">Workbook row validation</caption><thead><tr><th>Row</th><th>Event / venue</th><th>Date and price</th><th>Checks</th></tr></thead><tbody>{preview.rows.map(r=><tr key={r.row}><td>{r.row}</td><td>{r.title}<br/>{r.venue}</td><td>{r.date}{r.actual_start&&<p>Start: {r.actual_start}</p>}{r.actual_end&&<p>End: {r.actual_end}</p>}{r.price_type&&<p>{r.price_type} {r.amount_ugx===null?'':`UGX ${r.amount_ugx}`}</p>}</td><td>{r.errors.map((x,i)=><p className="error" key={i}>{x}</p>)}{r.warnings.map((x,i)=><p key={i}><strong>Review:</strong> {x}</p>)}{!r.errors.length&&<strong>Ready for draft import</strong>}</td></tr>)}</tbody></table></TableScroll>{preview.can_commit?<><label className="flex items-center gap-2"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>I reviewed these real-data rows and confirm creation of unverified drafts.</label><button className="primary" disabled={!confirmed||busy} onClick={()=>void send('commit')}>Import {preview.ready} drafts</button></>:<p>Correct errors in the workbook or directory, then preview again. No rows have been imported.</p>}</>}</section><form className="panel space-y-4" onSubmit={download}><h2>Export event report</h2>
 {exportError&&<p id="export-error" className="error" role="alert">{exportError}</p>}
 {exportNotice&&<p role="status">{exportNotice}</p>}
 <p className="muted">Reporting workbook includes occurrence IDs, actual dates, statuses and every ticket tier. It excludes internal notes, private contacts and verification evidence. This report is not a re-import template.</p><div className="grid md:grid-cols-2 gap-3">
 <label>From editorial date<input type="date" disabled={busy} value={from}
   onChange={e=>{setFrom(e.target.value);clearExportFeedback();}}/></label>
 <label>To editorial date<input ref={endDate} type="date" disabled={busy} value={to}
   aria-invalid={exportError===rangeError}
   aria-describedby={exportError===rangeError?'export-error':undefined}
   onChange={e=>{setTo(e.target.value);clearExportFeedback();}}/></label>
 </div>
 <button ref={downloadButton} aria-describedby={exportError&&exportError!==rangeError?'export-error':undefined} className="primary" disabled={busy}>Download Excel report</button></form></>;
}
