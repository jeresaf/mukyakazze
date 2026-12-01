import {useEffect,useId,useRef,useState,type FormEvent} from 'react';
import {api} from './api';
import {LoadingStatus, useConfirmation} from './WorkspaceControls';
import {traceEventWorkspace,useEventWorkspaceCommit} from './eventWorkspaceTrace';

type Tier={tier:string;kind:string;amount_ugx:number|null;note:string;ticket_url:string};
type ScheduleRow={id:string;version:number;editorial_date:string|null;starts_at:string|null;status:string;is_cancelled:boolean;can_edit:boolean;can_repeat:boolean};
const blank=():Tier=>({tier:'',kind:'PAID',amount_ugx:null,note:'',ticket_url:''});
const kinds=['UNKNOWN','FREE','PAID','CONDITIONAL_FREE'];
const label=(x:string)=>x.replaceAll('_',' ');

type RepeatScheduleProps = {
  occurrenceId: string;
  editorialDate: string;
  busy: boolean;
  onCreate: (dates: string[]) => Promise<boolean>;
};

function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000-')) return false;
  const date = new Date(value + 'T00:00:00Z');
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function RepeatSchedule({occurrenceId, editorialDate, busy, onCreate}: RepeatScheduleProps) {
  const [pattern, setPattern] = useState('weekly');
  const [count, setCount] = useState(3);
  const [dates, setDates] = useState('');
  const [error, setError] = useState('');
  const confirm = useConfirmation();
  const headingId = useId();
  const datesId = useId();
  const hintId = useId();
  const errorId = useId();
  const validCount = Number.isInteger(count) && count >= 1 && count <= 52;
  useEventWorkspaceCommit('recurrence', {occurrence: occurrenceId});

  function generate() {
    if (!validCount) return;
    const interval = pattern === 'weekly' ? 7 : 1;
    const next = Array.from({length: count}, (_, index) => {
      const date = new Date(editorialDate + 'T00:00:00Z');
      date.setUTCDate(date.getUTCDate() + (index + 1) * interval);
      return date.toISOString().slice(0, 10);
    });
    setDates(next.join('\n'));
    setError('');
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = dates.trim().split(/[\s,;]+/).filter(Boolean);
    if (values.length < 1 || values.length > 52 || !values.every(validDate)) {
      setError('Enter 1–52 dates in YYYY-MM-DD format.');
      return;
    }
    if (new Set(values).size !== values.length) {
      setError('Enter each repeat date once.');
      return;
    }
    setError('');
    if (await confirm({
      title: 'Create repeat drafts?',
      description: values.length + ' occurrences will use the saved schedule. Review and submit each new draft separately.',
      action: 'Create drafts',
    }) && await onCreate(values)) setDates('');
  }

  return <form id={'repeat-event-' + occurrenceId} className="space-y-3 border-t pt-4"
    aria-labelledby={headingId} onSubmit={submit}>
    <h2 id={headingId}>Repeat event schedule</h2>
    <p id={hintId} className="muted">Repeat the saved schedule, including overnight times and ticket prices.
      Each new session must be submitted and verified separately. Save any pending ticket edits first.</p>
    <div className="flex flex-wrap items-end gap-3">
      <label>Pattern<select className="block border rounded-md p-2 mt-1" value={pattern}
        onChange={event => setPattern(event.target.value)}>
        <option value="weekly">Weekly</option>
        <option value="daily">Daily</option>
        <option value="custom">Selected dates</option>
      </select></label>
      {pattern !== 'custom' && <>
        <label>Additional dates<input type="number" min={1} max={52} value={count}
          onChange={event => setCount(Number(event.target.value))}/></label>
        <button type="button" disabled={busy || !validCount} onClick={generate}>Prepare dates</button>
      </>}
    </div>
    <div>
      <label htmlFor={datesId}>Editorial dates (YYYY-MM-DD, one per line)</label>
      <textarea id={datesId} name="editorial_dates" className="block w-full border rounded-md p-2 mt-1"
        rows={5} required value={dates} aria-invalid={!!error} aria-describedby={error ? hintId + ' ' + errorId : hintId}
        onChange={event => { setDates(event.target.value); setError(''); }}/>
    </div>
    {error && <p id={errorId} role="alert" className="error">{error}</p>}
    <button className="primary" disabled={busy || !dates.trim()}>Create repeat drafts</button>
  </form>;
}

export function AdvancedEvents<T extends ScheduleRow>({row,isCurrent,onSaved}:{
  row:T; isCurrent:()=>boolean; onSaved:(updated:T,message:string)=>void
}){
 const [tiers,setTiers]=useState<Tier[]|null>(null),[version,setVersion]=useState<number|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const writePending = useRef(false);
 const editable=row.can_edit&&!row.is_cancelled&&['DRAFT','RETURNED'].includes(row.status);
 const occurrence = row.id;
 const rowVersion = row.version;
 useEventWorkspaceCommit('schedule', {occurrence, version: rowVersion});
 useEffect(() => {
   const request = new AbortController();
   setTiers(null);
   setVersion(null);
   setError('');
   traceEventWorkspace('ticket-start', {occurrence, version: rowVersion});
   void api<{version:number;tiers:Tier[]}>('events/'+occurrence+'/ticket-tiers/','GET',undefined,request.signal)
     .then(result => {
       if (!request.signal.aborted) {
         traceEventWorkspace('ticket-applied', {occurrence, version: result.version});
         setTiers(result.tiers);
         setVersion(result.version);
       }
     }).catch(failure => {
       if (!request.signal.aborted) setError(String(failure));
     });
   return () => request.abort();
 },[occurrence,rowVersion]);
 function update(i:number,changes:Partial<Tier>){setTiers(old=>old?.map((t,j)=>i===j?{...t,...changes}:t)??null);}
 async function save(event:FormEvent) {
   event.preventDefault();
   if (!tiers || version!==rowVersion || writePending.current || !isCurrent()) return;
   writePending.current=true;
   setBusy(true);
   setError('');
   try {
     const updated=await api<T>('events/'+occurrence+'/ticket-tiers/','PUT',{expected_version:version,tiers});
     if (isCurrent()) onSaved(updated,'Ticket tiers saved.');
     else traceEventWorkspace('ticket-write-ignored',{occurrence,version:updated.version});
   } catch(failure) {
     if (isCurrent()) setError(String(failure));
   } finally {
     writePending.current=false;
     setBusy(false);
   }
 }

 async function createRepeats(dates: string[]) {
   if (writePending.current || !isCurrent()) return false;
   writePending.current=true;
   setBusy(true);
   setError('');
   try {
     const result = await api<{source: T; created_ids: string[]}>('events/' + row.id + '/repeat/', 'POST',
       {expected_version: row.version, dates});
     if (!isCurrent()) return false;
     onSaved(result.source, result.created_ids.length + ' repeat occurrences created as drafts.');
     return true;
   } catch (error) {
     if (isCurrent()) setError(String(error));
     return false;
   } finally {
     writePending.current=false;
     setBusy(false);
   }
 }
 return <div className="border-t pt-4 space-y-4">{error&&<p role="alert" className="error">{error}</p>}<h2>Additional ticket tiers</h2><p className="muted">General admission is edited in the main event form. Each session has its own ticket prices.</p>{tiers===null?(!error&&<LoadingStatus>Loading ticket tiers…</LoadingStatus>):<form className="space-y-3" onSubmit={save}>{tiers.length===0&&<p className="muted">No additional ticket tiers.</p>}{tiers.map((t,i)=><fieldset key={i} disabled={!editable||busy||version!==row.version} className="border rounded-md p-3 space-y-2"><legend>Tier {i+1}</legend><div className="grid md:grid-cols-2 gap-3"><label>Tier name<input required maxLength={80} value={t.tier} onChange={e=>update(i,{tier:e.target.value})}/></label><label>Price type<select className="block w-full border rounded-md p-2 mt-1" value={t.kind} onChange={e=>update(i,{kind:e.target.value,amount_ugx:e.target.value==='FREE'?0:null})}>{kinds.map(k=><option key={k} value={k}>{label(k)}</option>)}</select></label>{t.kind==='PAID'&&<label>Amount (UGX)<input type="number" min={1} max={999999999999} step={1} required value={t.amount_ugx??''} onChange={e=>update(i,{amount_ugx:e.target.value?Number(e.target.value):null})}/></label>}<label>Note<input maxLength={250} required={t.kind==='CONDITIONAL_FREE'} value={t.note} onChange={e=>update(i,{note:e.target.value})}/></label><label>Ticket link<input type="url" maxLength={500} value={t.ticket_url} onChange={e=>update(i,{ticket_url:e.target.value})}/></label></div>{editable&&<button type="button" onClick={()=>setTiers(old=>old?.filter((_,j)=>j!==i)??null)}>Remove tier</button>}</fieldset>)}{editable&&<div className="flex gap-2"><button type="button" disabled={busy||tiers.length>=12||version!==row.version} onClick={()=>setTiers(old=>[...(old??[]),blank()])}>Add ticket tier</button><button className="primary" disabled={busy||version!==row.version}>Save ticket tiers</button></div>}</form>}
 {editable&&row.can_repeat&&row.editorial_date&&row.starts_at&&<RepeatSchedule
   occurrenceId={row.id} editorialDate={row.editorial_date} busy={busy} onCreate={createRepeats}/>}
 </div>;
}

type Stats={active:number;cancelled:number;by_status:Record<string,number>};
export function EventStatistics(){const [data,setData]=useState<Stats|null>(null),[error,setError]=useState('');async function load(){try{setData(await api<Stats>('events/statistics/'));setError('');}catch(e){setError(String(e));}}useEffect(()=>{void load();},[]);return <section className="panel space-y-3"><div className="flex justify-between items-center"><h2>Event activity</h2><button onClick={()=>void load()}>Refresh counts</button></div><p className="muted">Occurrences visible to your account. Cancelled occurrences are counted separately.</p>{error&&<p role="alert" className="error">{error}</p>}{data&&<div className="grid grid-cols-2 md:grid-cols-4 gap-3">{Object.entries({'Active':data.active,'Draft':data.by_status.DRAFT,'Submitted':data.by_status.SUBMITTED,'Under review':data.by_status.UNDER_REVIEW,'Returned':data.by_status.RETURNED,'Verified':data.by_status.VERIFIED,'Rejected':data.by_status.REJECTED,'Cancelled':data.cancelled}).map(([k,v])=><div key={k} className="border rounded-md p-3"><p className="muted">{k}</p><p className="text-2xl font-bold">{v}</p></div>)}</div>}</section>;}
