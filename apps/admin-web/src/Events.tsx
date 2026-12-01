import {LoadingStatus, TableScroll} from './WorkspaceControls';
import {useEffect,useId,useRef,useState,type FormEvent} from 'react';
import {api,type Page,type Session} from './api';
import {AdvancedEvents} from './AdvancedEvents';
import {EventAssignments} from './EventAssignments';
import {traceEventWorkspace,useEventWorkspaceCommit} from './eventWorkspaceTrace';

type Choice={id:string;name?:string;label?:string;parent_name?:string};
type Draft={title:string;category_id:string;promoter_id:string;description:string;venue_id:string;poster_id:string;editorial_date:string;starts_at:string;ends_at:string;source:string;notes:string;price_type:string;amount_ugx:string;price_note:string;ticket_url:string};
type EventRow=Omit<Draft,'amount_ugx'|'category_id'|'venue_id'|'promoter_id'|'poster_id'|'editorial_date'|'starts_at'|'ends_at'> & {id:string;event_id:string;category_id:string|null;promoter_id:string|null;venue_id:string|null;poster_id:string|null;editorial_date:string|null;starts_at:string|null;ends_at:string|null;amount_ugx:number|null;category_name:string;promoter_name:string;venue_name:string;area_name:string;poster_name:string;status:string;version:number;is_cancelled:boolean;can_edit:boolean;can_review:boolean;can_repeat:boolean;shared_event:boolean};
type Decision={id:string;action:string;reason:string;method:string;evidence:string;actor_id:string;created_at:string;version:number};
const empty:Draft={title:'',category_id:'',promoter_id:'',description:'',venue_id:'',poster_id:'',editorial_date:'',starts_at:'',ends_at:'',source:'',notes:'',price_type:'UNKNOWN',amount_ugx:'',price_note:'',ticket_url:''};
const states=['DRAFT','SUBMITTED','UNDER_REVIEW','RETURNED','VERIFIED','REJECTED'];
const readable=(x:string)=>x.replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
function Selector({label,resource,value,selectedLabel,onChange}:{label:string;resource:string;value:string;selectedLabel:string;onChange:(value:string,label:string)=>void}){
 const [q,setQ]=useState(''),[page,setPage]=useState(1),[data,setData]=useState<Page<Choice>|null>(null),[error,setError]=useState('');
 async function load(p:number,term:string){try{const params=new URLSearchParams({page:String(p),search:term,status:'active'});if(resource==='media')params.set('kind','poster');setData(await api<Page<Choice>>(resource+'/?'+params));setPage(p);setError('');}catch(e){setError(String(e));}}
 useEffect(()=>{void load(1,'');},[resource]);
 const options=data?.results??[];const name=(x:Choice)=>(x.label||x.name||x.id)+(x.parent_name?' — '+x.parent_name:'');
 return <div role="group" aria-label={label+" lookup"} className="space-y-1"><label>Find {label.toLowerCase()}<input value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();void load(1,q);}}} placeholder="Search directory"/></label><div className="flex gap-2"><button type="button" aria-label={"Find "+label.toLowerCase()} onClick={()=>void load(1,q)}>Find</button><button type="button" aria-label={"Previous "+label.toLowerCase()+" results"} disabled={!data?.previous} onClick={()=>void load(page-1,q)}>Previous</button><button type="button" aria-label={"Next "+label.toLowerCase()+" results"} disabled={!data?.next} onClick={()=>void load(page+1,q)}>Next</button></div><label>{label}<select aria-label={label} className="block w-full border rounded-md p-2 mt-1" value={value} onChange={e=>{const x=options.find(x=>x.id===e.target.value);onChange(e.target.value,x?name(x):'');}}><option value="">Not selected</option>{value&&!options.some(x=>x.id===value)&&<option value={value}>{selectedLabel||value}</option>}{options.map(x=><option key={x.id} value={x.id}>{name(x)}</option>)}</select></label>{error&&<p role="alert" className="error">{error}</p>}</div>;
}
function toDraft(row:EventRow):Draft{return {...empty,title:row.title,category_id:row.category_id||'',promoter_id:row.promoter_id||'',description:row.description,venue_id:row.venue_id||'',poster_id:row.poster_id||'',editorial_date:row.editorial_date||'',starts_at:row.starts_at?.slice(0,16)||'',ends_at:row.ends_at?.slice(0,16)||'',source:row.source,notes:row.notes,price_type:row.price_type,amount_ugx:row.amount_ugx===null?'':String(row.amount_ugx),price_note:row.price_note,ticket_url:row.ticket_url};}
function payload(d:Draft){return {...d,category_id:d.category_id||null,promoter_id:d.promoter_id||null,venue_id:d.venue_id||null,poster_id:d.poster_id||null,editorial_date:d.editorial_date||null,starts_at:d.starts_at?d.starts_at+':00+03:00':null,ends_at:d.ends_at?d.ends_at+':00+03:00':null,amount_ugx:d.price_type==='FREE'?0:d.price_type==='PAID'&&d.amount_ugx?Number(d.amount_ugx):null};}
function EventForm({row,onSave,onClose}:{row:EventRow|null;onSave:(row:EventRow)=>void;onClose:()=>void}){
 const [d,setD]=useState<Draft>(row?toDraft(row):empty),[labels,setLabels]=useState<Record<string,string>>({category_id:row?.category_name||'',venue_id:row?.venue_name||'',promoter_id:row?.promoter_name||'',poster_id:row?.poster_name||''}),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 function change(key:keyof Draft,value:string){setD(old=>({...old,[key]:value}));}
 async function save(e:FormEvent){e.preventDefault();setBusy(true);setError('');try{const values=payload(d);const changes=row?Object.fromEntries(Object.entries(values).filter(([k])=>values[k as keyof typeof values]!==payload(toDraft(row))[k as keyof typeof values])):values;if(row&&!Object.keys(changes).length){setError('No changes supplied.');return;}onSave(await api<EventRow>(row?'events/'+row.id+'/':'events/',row?'PATCH':'POST',row?{...changes,expected_version:row.version}:changes));}catch(e){setError(String(e));}finally{setBusy(false);}}
 const scheduleHelp = useId();
 const text=(key:keyof Draft,label:string,max:number,required=false,type='text')=><label>{label}<input type={type} aria-describedby={type==="date"||type==="datetime-local"?scheduleHelp:undefined} maxLength={max} required={required} value={d[key]} onChange={e=>change(key,e.target.value)}/></label>;
 return <form className="panel space-y-5" onSubmit={save}><h2>{row?'Edit draft':'Register event draft'}</h2><p className="muted">Only the title is required to save a draft. Complete the schedule, category, venue and source before submitting.</p>{error&&<p role="alert" className="error">{error}</p>}{row?.shared_event&&<p className="muted">This event has multiple sessions. Shared title, category, organiser and description cannot be changed here; edit session-specific fields only.</p>}{text('title','Event name',200,true)}<label>Description<textarea className="block w-full border rounded-md p-2 mt-1" rows={3} maxLength={5000} value={d.description} onChange={e=>change('description',e.target.value)}/></label><div className="grid md:grid-cols-2 gap-4">{([{key:'category_id',resource:'categories',label:'Category'},{key:'venue_id',resource:'venues',label:'Venue'},{key:'promoter_id',resource:'promoters',label:'Promoter'},{key:'poster_id',resource:'media',label:'Event poster'}] as const).map(x=><Selector key={x.key} label={x.label} resource={x.resource} value={d[x.key]} selectedLabel={labels[x.key]} onChange={(id,name)=>{change(x.key,id);setLabels(old=>({...old,[x.key]:name}));}}/>)}</div><h2>Schedule — Kampala time (UTC+3)</h2><div className="grid md:grid-cols-3 gap-4">{text('editorial_date','Editorial date',10,false,'date')}{text('starts_at','Actual start date and time',16,false,'datetime-local')}{text('ends_at','Actual end date and time',16,false,'datetime-local')}</div><p id={scheduleHelp} className="muted">Enter the actual calendar dates and times. For a Friday-night event that starts Saturday at 01:00, use Friday as the editorial date and Saturday at 01:00 as the actual start.</p><h2>Ticket information</h2><div className="grid md:grid-cols-2 gap-4"><label>Price type<select aria-label="Price type" className="block w-full border rounded-md p-2 mt-1" value={d.price_type} onChange={e=>{change('price_type',e.target.value);change('amount_ugx','');}}>{['UNKNOWN','FREE','PAID','CONDITIONAL_FREE'].map(x=><option key={x} value={x}>{readable(x)}</option>)}</select></label>{d.price_type==='PAID'&&<label>Amount (UGX)<input type="number" min={1} max={999999999999} step={1} required value={d.amount_ugx} onChange={e=>change('amount_ugx',e.target.value)}/></label>}{text('price_note','Price note / conditions',250)}{text('ticket_url','Ticket link',500,false,'url')}</div><h2>Verification source</h2>{text('source','Source (official listing, call reference, etc.)',500)}<label>Internal notes<textarea className="block w-full border rounded-md p-2 mt-1" rows={3} maxLength={5000} value={d.notes} onChange={e=>change('notes',e.target.value)}/></label><div className="flex gap-2"><button className="primary" disabled={busy}>{busy?'Saving…':'Save draft'}</button><button type="button" disabled={busy} onClick={()=>{if(window.confirm('Discard unsaved changes?'))onClose();}}>Close</button></div></form>;
}
export function Events({reviewOnly,permissions,initialCreate=false}:{reviewOnly:boolean;permissions:Session['permissions'];initialCreate?:boolean}){
 const [data,setData]=useState<Page<EventRow>|null>(null),[page,setPage]=useState(1),[search,setSearch]=useState(''),[status,setStatus]=useState(reviewOnly?'SUBMITTED':'all'),[from,setFrom]=useState(''),[to,setTo]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[editing,setEditing]=useState<EventRow|null|undefined>(initialCreate&&!reviewOnly&&permissions.create_events?null:undefined),[selected,setSelected]=useState<EventRow|null>(null),[history,setHistory]=useState<Page<Decision>|null>(null),[historyPage,setHistoryPage]=useState(1),[action,setAction]=useState(''),[reason,setReason]=useState(''),[method,setMethod]=useState(''),[evidence,setEvidence]=useState('');
 const [filters,setFilters]=useState<Record<string,string>>({}),[filterLabels,setFilterLabels]=useState<Record<string,string>>({}),[cancelled,setCancelled]=useState('all'),[assigned,setAssigned]=useState('');
 const selectionEpoch = useRef(0);
 const activeSelection = useRef<EventRow|null>(null);
 const historyRequest = useRef<AbortController|null>(null);
 const listRequest = useRef<AbortController|null>(null);
 const lastQuery = useRef(new URLSearchParams());
 const transitionPending = useRef(false);
 const [loading,setLoading]=useState(true);
 const scope = selectionEpoch.current;
 const scheduleKey = selected ? 'schedule:' + selected.id : null;
 const assignmentsKey = selected ? 'assignments:' + selected.id + ':' + selected.version : null;
 useEventWorkspaceCommit('events', {
   occurrence: selected?.id ?? null, version: selected?.version ?? null, epoch: scope,
   scheduleKey, assignmentsKey,
 });

 async function readList(query: URLSearchParams) {
   listRequest.current?.abort();
   const request = new AbortController();
   listRequest.current = request;
   setLoading(true);
   traceEventWorkspace('list-start', {epoch: selectionEpoch.current});
   try {
     const rows = await api<Page<EventRow>>('events/?'+query,'GET',undefined,request.signal);
     if (!request.signal.aborted) {
       traceEventWorkspace('list-applied', {epoch: selectionEpoch.current});
       setData(rows);
       setPage(Number(query.get('page')));
     }
   } catch (failure) {
     if (!request.signal.aborted) setError(String(failure));
   } finally {
     if (!request.signal.aborted) setLoading(false);
   }
 }

 function load(p=1,s=status) {
   const query = new URLSearchParams({page:String(p),search,status:s});
   if(from)query.set('from',from);
   if(to)query.set('to',to);
   for(const [key,value] of Object.entries(filters)){if(value)query.set(key,value);}
   if(cancelled!=='all')query.set('cancelled',cancelled);
   if(assigned)query.set('assigned',assigned);
   lastQuery.current = query;
   setError('');
   return readList(query);
 }

 useEffect(() => {
   void load();
   return () => {
     selectionEpoch.current++;
     historyRequest.current?.abort();
     listRequest.current?.abort();
   };
 }, []);

 async function loadHistory(row:EventRow,p=1) {
   historyRequest.current?.abort();
   const request = new AbortController();
   historyRequest.current = request;
   const epoch = selectionEpoch.current;
   const fields = {occurrence: row.id, version: row.version, epoch, page: p};
   traceEventWorkspace('history-start', fields);
   try {
     const result = await api<Page<Decision>>('events/'+row.id+'/history/?page='+p,'GET',undefined,request.signal);
     if (!request.signal.aborted && epoch === selectionEpoch.current) {
       traceEventWorkspace('history-applied', fields);
       setHistory(result);
       setHistoryPage(p);
     }
   } catch (failure) {
     if (!request.signal.aborted && epoch === selectionEpoch.current) setError(String(failure));
   } finally {
     if (request.signal.aborted) traceEventWorkspace('history-aborted', fields);
   }
 }

 function select(row: EventRow) {
   const current = activeSelection.current;
   const next = current?.id === row.id && current.version > row.version ? current : row;
   selectionEpoch.current++;
   activeSelection.current = next;
   traceEventWorkspace('selected', {occurrence: next.id, version: next.version, epoch: selectionEpoch.current});
   setError('');
   setNotice('');
   setSelected(next);
   setEditing(undefined);
   setAction('');
   setReason('');
   setMethod('');
   setEvidence('');
   setHistory(null);
   void loadHistory(next);
 }

 function edit(row:EventRow|null) {
   selectionEpoch.current++;
   historyRequest.current?.abort();
   activeSelection.current = row;
   setSelected(row);
   setNotice('');
   setError('');
   setEditing(row);
 }

 function finishSave(epoch: number, row: EventRow, message: string) {
   const current = activeSelection.current;
   if (epoch !== selectionEpoch.current || (current && (current.id !== row.id || current.version > row.version))) {
     traceEventWorkspace('save-ignored', {occurrence: row.id, version: row.version, epoch});
     return;
   }
   activeSelection.current = row;
   traceEventWorkspace('save-applied', {occurrence: row.id, version: row.version, epoch});
   setEditing(undefined);
   setSelected(row);
   setAction('');
   setNotice(message);
   void loadHistory(row);
   void readList(lastQuery.current);
 }

 function closeEditor() {
   selectionEpoch.current++;
   setEditing(undefined);
   const row = activeSelection.current;
   if (row) void loadHistory(row);
 }

 async function transition(e:FormEvent) {
   e.preventDefault();
   if(!selected||transitionPending.current)return;
   transitionPending.current=true;
   setBusy(true);
   setError('');
   setNotice('');
   try {
     const row=await api<EventRow>('events/'+selected.id+'/actions/','POST',
       {expected_version:selected.version,action,reason,method,evidence});
     if (scope !== selectionEpoch.current) return;
     setReason('');
     setMethod('');
     setEvidence('');
     finishSave(scope,row,'Event action recorded.');
   } catch(failure) {
     if (scope === selectionEpoch.current) setError(String(failure));
   } finally {
     transitionPending.current=false;
     setBusy(false);
   }
 }
 const actions:string[]=[];if(selected){if(!selected.is_cancelled){if(selected.can_edit&&['DRAFT','RETURNED'].includes(selected.status))actions.push('submit');if(selected.can_review){if(selected.status==='SUBMITTED')actions.push('review','return');if(selected.status==='UNDER_REVIEW')actions.push('verify','return','reject');}if(permissions.manage_events&&['VERIFIED','REJECTED','SUBMITTED','UNDER_REVIEW'].includes(selected.status))actions.push('reopen');if(permissions.review_events)actions.push('cancel');}else if(permissions.review_events)actions.push('restore');}
 return <><div className="flex flex-wrap gap-3 justify-between items-center"><h1>{reviewOnly?'Verification queue':'Event collection'}</h1>{permissions.create_events&&!reviewOnly&&<button className="primary" onClick={()=>edit(null)}>New event</button>}</div>{error&&<p role="alert" className="error">{error}</p>}{notice&&<p role="status">{notice}</p>}{editing!==undefined&&<EventForm key={editing?.id||'new'} row={editing} onSave={row=>finishSave(scope,row,'Draft saved.')} onClose={closeEditor}/>}
 <section className="panel space-y-4"><h2>Event directory</h2><form className="flex flex-wrap items-end gap-3" onSubmit={e=>{e.preventDefault();void load();}}><label>Search<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Event or venue"/></label><label>Status<select className="block border rounded-md p-2 mt-1" value={status} onChange={e=>{setStatus(e.target.value);void load(1,e.target.value);}}>{['all',...states].map(s=><option key={s} value={s}>{readable(s)}</option>)}</select></label><label>From (editorial date)<input type="date" value={from} onChange={e=>setFrom(e.target.value)}/></label><label>To<input type="date" value={to} onChange={e=>setTo(e.target.value)}/></label><div className="w-full grid md:grid-cols-2 gap-3">{[{key:'category',resource:'categories',label:'Category'},{key:'venue',resource:'venues',label:'Venue'},{key:'area',resource:'areas',label:'Area'},{key:'promoter',resource:'promoters',label:'Promoter'}].map(f=><Selector key={f.key} label={f.label} resource={f.resource} value={filters[f.key]||''} selectedLabel={filterLabels[f.key]||''} onChange={(id,name)=>{setFilters(old=>({...old,[f.key]:id}));setFilterLabels(old=>({...old,[f.key]:name}));}}/>)}</div><label>Cancellation<select className="block border rounded-md p-2 mt-1" value={cancelled} onChange={e=>setCancelled(e.target.value)}><option value="all">All</option><option value="false">Active</option><option value="true">Cancelled</option></select></label><label>Assignment<select className="block border rounded-md p-2 mt-1" value={assigned} onChange={e=>setAssigned(e.target.value)}><option value="">All visible events</option><option value="collection">Assigned to me for collection</option><option value="review">Assigned to me for review</option><option value="unassigned_review">No assigned reviewer</option></select></label><button>Search</button></form>{loading&&<LoadingStatus>Loading events…</LoadingStatus>}<TableScroll label="Entertainment events"><table><caption className="sr-only">Entertainment events</caption><thead><tr><th>Event</th><th>Editorial date / start</th><th>Venue</th><th>Price</th><th>Status</th><th>Actions</th></tr></thead><tbody>{data?.results.map(r=><tr key={r.id}><td>{r.title}<br/><span className="muted">{r.category_name}</span></td><td>{r.editorial_date||'—'}<br/>{r.starts_at?.slice(11,16)||'—'}</td><td>{r.venue_name||'—'}</td><td>{r.price_type==='PAID'?`UGX ${r.amount_ugx?.toLocaleString('en-UG')}`:readable(r.price_type)}</td><td>{readable(r.status)}{r.is_cancelled?' · Cancelled':''}</td><td><button onClick={()=>select(r)}>View</button></td></tr>)}</tbody></table></TableScroll>{data?.count===0&&<p>No events match the filters.</p>}<div className="flex flex-wrap gap-3 items-center"><button disabled={loading||!data?.previous} onClick={()=>void load(page-1)}>Previous</button><span>Page {page} · {data?.count??'—'} events</span><button disabled={loading||!data?.next} onClick={()=>void load(page+1)}>Next</button></div></section>
 {selected&&editing===undefined&&<section className="panel space-y-4"><h2>{selected.title} · {readable(selected.status)}{selected.is_cancelled?' · Cancelled':''}</h2><p>{selected.category_name||'No category'} · {selected.venue_name||'No venue'} {selected.area_name}</p><p>Actual start: {selected.starts_at||'Not set'} · End: {selected.ends_at||'Not set'}</p><p>Editorial date: {selected.editorial_date||'Not set'} · Promoter: {selected.promoter_name||'Not set'}</p><p>Price: {readable(selected.price_type)} {selected.amount_ugx??''} {selected.price_note}</p><p>Ticket link: {selected.ticket_url||'Not set'}</p><p className="whitespace-pre-wrap">{selected.description}</p><p>Source: {selected.source||'Not set'}</p><p className="whitespace-pre-wrap">Internal notes: {selected.notes}</p>{selected.poster_id&&<img className="max-h-64 object-contain" src={'/api/v1/admin/media/'+selected.poster_id+'/content/'} alt={selected.poster_name||'Event poster'}/>}{selected.can_edit&&!selected.is_cancelled&&['DRAFT','RETURNED'].includes(selected.status)&&<button onClick={()=>edit(selected)}>Edit draft</button>}{actions.length>0&&<form className="space-y-3" onSubmit={transition}><h2>Workflow action</h2><label>Action<select aria-label="Action" className="block border rounded-md p-2 mt-1" required value={action} onChange={e=>setAction(e.target.value)}><option value="">Choose action</option>{actions.map(a=><option key={a} value={a}>{readable(a)}</option>)}</select></label><label>Reason<input required={!!action&&action!=='submit'} maxLength={2000} value={reason} onChange={e=>setReason(e.target.value)}/></label>{action==='verify'&&<><label>Verification method<input required maxLength={100} value={method} onChange={e=>setMethod(e.target.value)}/></label><label>Evidence / confirmation reference<textarea className="block w-full border rounded-md p-2" required maxLength={3000} value={evidence} onChange={e=>setEvidence(e.target.value)}/></label></>}<button className="primary" disabled={busy||!action}>Record action</button></form>}<AdvancedEvents key={scheduleKey} row={selected} isCurrent={()=>scope===selectionEpoch.current&&activeSelection.current?.id===selected.id&&activeSelection.current.version===selected.version} onSaved={(updated,message)=>finishSave(scope,updated,message)}/><EventAssignments key={assignmentsKey} row={selected} manage={permissions.manage_events} onSaved={(updated,message)=>finishSave(scope,updated,message)}/><h2>Verification history</h2>{history?.results.map(h=><div className="border-b pb-2" key={h.id}><strong>{readable(h.action)}</strong> · {new Date(h.created_at).toLocaleString('en-GB',{timeZone:'Africa/Kampala'})}<p>{h.reason}</p>{h.method&&<p>Method: {h.method}</p>}{h.evidence&&<p>Evidence: {h.evidence}</p>}<p className="muted">Actor: {h.actor_id} · version {h.version}</p></div>)}{history?.count===0&&<p>No workflow actions yet.</p>}<div className="flex gap-2"><button disabled={!history?.previous} onClick={()=>void loadHistory(selected,historyPage-1)}>Previous</button><button disabled={!history?.next} onClick={()=>void loadHistory(selected,historyPage+1)}>Next</button></div></section>}</>;
}
