import {downloadWorkbook} from './downloadWorkbook';
import {TableScroll} from './WorkspaceControls';
import {useEffect,useState,type FormEvent} from 'react';
import {api} from './api';

type Count={label:string;count:number;id?:string|null};
type Staff={id:string;label:string;creator_occurrences:number;current_submissions:number;collection_assignments:number;review_assignments:number;verify_actions:number};
type Issue={number:number;week_start:string;state:string;ready:boolean;checks_passed:number;checks_total:number;selected:number;picks:number;paid_disclosures:number};
type Report={from:string;to:string;active:number;cancelled:number;by_status:Count[];categories:Count[];venues:Count[];areas:Count[];by_date:Count[];verification:{actions:Count[];completed_cycles:number;mean_hours:number|null};staff:Staff[]|null;issues:Issue[]|null};
const today=()=>{const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Africa/Kampala',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());return ['year','month','day'].map(k=>parts.find(p=>p.type===k)?.value).join('-');};
function shift(d:string,n:number){const x=new Date(d+'T00:00:00Z');x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10);}
function Breakdown({title,rows,codes=false}:{title:string;rows:Count[];codes?:boolean}){const max=Math.max(1,...rows.map(x=>x.count));return <section className="panel space-y-3"><h2>{title}</h2>{!rows.length?<p className="muted">No matching records.</p>:<div className="space-y-3">{rows.slice(0,30).map((x,i)=><div key={x.id??i}><div className="flex justify-between gap-3 text-sm"><span className="break-words min-w-0">{codes ? x.label.replaceAll('_',' ') : x.label}</span><strong>{x.count}</strong></div><div className="chart-track mt-1" aria-hidden="true"><div className="chart-fill" style={{width:100*x.count/max+'%',background:'#c4a100'}}/></div></div>)}</div>}{rows.length>30&&<p className="muted">Showing 30 of {rows.length} groups. Download Excel for the complete breakdown.</p>}</section>;}
// Match visually identical names without changing the source labels or totals.
function repeatedStaffIds(rows: Staff[] | null | undefined) {
  const first = new Map<string, string>();
  const repeated = new Set<string>();
  for (const {id, label} of rows ?? []) {
    const key = label.normalize('NFC').trim().replace(/\s+/g, ' ').toLowerCase();
    const previous = first.get(key);
    if (previous === undefined) first.set(key, id);
    else {
      repeated.add(previous);
      repeated.add(id);
    }
  }
  return repeated;
}

export function Reports(){const [from,setFrom]=useState(()=>today().slice(0,8)+'01'),[to,setTo]=useState(today),[data,setData]=useState<Report|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const [downloadStarted,setDownloadStarted]=useState(false);
 const showStaffId = repeatedStaffIds(data?.staff);
 const datesChanged = data !== null && (data.from !== from || data.to !== to);
 function editDate(setDate: (value: string) => void, value: string) {
   setDownloadStarted(false);
   setDate(value);
 }
 // Keep the invoking button focusable while a request is in flight.
 // aria-disabled needs matching guards on both clicks and form submission.
 async function load(a=from,b=to){if(busy)return;setDownloadStarted(false);setBusy(true);setError('');setData(null);try{setData(await api<Report>('reports/?'+new URLSearchParams({from:a,to:b})));}catch(e){setError(String(e));}finally{setBusy(false);}}
 useEffect(()=>{void load();},[]);
 function preset(n:number){if(busy)return;const end=today(),start=n===0?end.slice(0,8)+'01':shift(end,1-n);setFrom(start);setTo(end);void load(start,end);}
 async function download(){if(busy||!data||datesChanged)return;setDownloadStarted(false);setBusy(true);setError('');try{const r=await fetch('/api/v1/admin/reports/export/?'+new URLSearchParams({from:data.from,to:data.to}),{credentials:'same-origin',cache:'no-store'});if(!r.ok)throw Error('Report export failed. Refresh or narrow the date range.');await downloadWorkbook(r,'mukyakazze-operational-report.xlsx');setDownloadStarted(true);}catch(e){setError(String(e));}finally{setBusy(false);}}
 return <><h1>Reports &amp; analytics</h1><p className="muted">Operational reports for authorised managers. Counts use editorial dates, not the dates staff performed their work.</p><form className="panel space-y-3 report-controls" onSubmit={(e:FormEvent)=>{e.preventDefault();void load();}}><h2>Reporting period</h2><div className="flex flex-wrap gap-2">{[[7,'Last 7 days'],[0,'This month'],[30,'Last 30 days'],[365,'Last 365 days']].map(([n,label])=><button type="button" key={n} aria-disabled={busy} onClick={()=>preset(Number(n))}>{label}</button>)}</div><div className="grid sm:grid-cols-2 gap-3"><label>From editorial date<input type="date" required value={from} onChange={e=>editDate(setFrom, e.target.value)}/></label><label>To editorial date<input type="date" required value={to} onChange={e=>editDate(setTo, e.target.value)}/></label></div><div className="flex flex-wrap gap-2"><button className="primary" aria-disabled={busy}>Run report</button><button type="button" disabled={!data||datesChanged} aria-disabled={busy||!data||datesChanged} onClick={()=>void download()}>Download Excel report</button></div><p className="muted">Maximum 366 days and 5,000 occurrences. Unscheduled drafts are excluded. Export is recalculated from current saved data.</p></form><p className={busy || datesChanged ? "muted" : "sr-only"} role="status" aria-atomic="true">
   {busy ? 'Working…' : datesChanged ?
     'Results still show the previous period. Run report to apply the changed dates.' :
     error || !data ? '' :
     `${downloadStarted ? 'Excel report download started. ' : ''}Report ready for ${data.from} – ${data.to}. ${data.active} active, ${data.cancelled} cancelled.`}
 </p>{error&&<p role="alert" className="error">{error}</p>}{data&&<><p className="muted">Showing {data.from} – {data.to} · current saved data</p><div className="metric-grid">{[{label:'Active occurrences',value:data.active},{label:'Cancelled',value:data.cancelled},{label:'Completed verification cycles',value:data.verification.completed_cycles},{label:'Mean submission to verification',value:data.verification.mean_hours===null?'—':data.verification.mean_hours+' h'}].map((x,i)=><div className={'metric metric-'+i} key={x.label}><span>{x.label}</span><strong>{x.value}</strong></div>)}</div><div className="dashboard-columns"><Breakdown title="Event statuses" codes rows={data.by_status}/><Breakdown title="Categories" rows={data.categories}/><Breakdown title="Venues" rows={data.venues}/><Breakdown title="Areas" rows={data.areas}/><Breakdown title="Editorial dates" rows={data.by_date}/><Breakdown title="Historical review actions" codes rows={data.verification.actions}/></div><p className="muted">Verification timing includes completed submit-to-verify cycles for non-cancelled occurrences in the date cohort. It excludes incomplete cycles; repeat decisions can count more than once.</p>{data.staff!==null&&<section className="panel space-y-3"><h2>Staff activity</h2><p className="muted">Administrators only. Creator counts include recurring occurrences under the original creator; submissions and assignments are current fields. Verify actions are historical counts, not a staff ranking.</p><TableScroll label="Staff activity"><table className="report-table"><caption className="sr-only">Staff activity</caption><thead><tr><th scope="col">Staff</th><th scope="col">Creator occurrences</th><th scope="col">Current submissions</th><th scope="col">Collection assignments</th><th scope="col">Review assignments</th><th scope="col">Verify actions</th></tr></thead><tbody>{data.staff.map(x=><tr key={x.id}><th scope="row">{x.label}{showStaffId.has(x.id) && <span className="block text-xs">Staff ID: {x.id}</span>}</th><td>{x.creator_occurrences}</td><td>{x.current_submissions}</td><td>{x.collection_assignments}</td><td>{x.review_assignments}</td><td>{x.verify_actions}</td></tr>)}</tbody></table></TableScroll>{!data.staff.length&&<p>No staff activity in this period.</p>}</section>}{data.issues!==null&&<section className="panel space-y-3"><h2>Weekly editorial reports</h2><p className="muted">Issues with a week start in the reporting period. Current readiness; paid disclosures are not recorded charges or revenue.</p><TableScroll label="Weekly editorial reports"><table className="report-table"><caption className="sr-only">Weekly editorial reports</caption><thead><tr><th scope="col">Issue</th><th scope="col">Week start</th><th scope="col">State</th><th scope="col">Ready</th><th scope="col">Checks</th><th scope="col">Selected</th><th scope="col">Picks</th><th scope="col">Paid disclosures</th></tr></thead><tbody>{data.issues.map(x=><tr key={x.number}><th scope="row">{x.number}</th><td>{x.week_start}</td><td>{x.state}</td><td>{x.ready?'Yes':'No'}</td><td>{x.checks_passed}/{x.checks_total}</td><td>{x.selected}</td><td>{x.picks}/7</td><td>{x.paid_disclosures}</td></tr>)}</tbody></table></TableScroll>{!data.issues.length&&<p>No issues starting in this period.</p>}</section>}</>}</>;
}
