import { PublicRevisionCheck } from './PublicRevisionCheck';
import { useEffect, useState, type FormEvent } from 'react';
import { api } from './api';
import { LoadingStatus, useConfirmation } from './WorkspaceControls';

type EventPreview = {
  title: string;
  description: string;
  startsAt: string;
  endsAt: string | null;
  venue: { name: string; locality: string };
  category: { label: string };
  organizer: { name: string } | null;
  price: { kind: string; amount: number | null };
  asset: { alt: string } | null;
};
type Detail = {
  preview: { snapshot: { event: EventPreview }; source_digest: string; image_available: boolean } | null;
  revisions: { id: string; number: number; state: string; snapshot: { event: EventPreview; image: { sha256: string; bytes: number } | null };
    source_digest: string; actions: string[]; review: { rights: string; privacy: string };
    history: { action: string; reason: string; created_at: string }[] }[];
  active: string | null;
  actions: string[];
  synchronization: { sequence: number; acknowledged: number; acknowledged_at: string | null; dependency_changes_pending: boolean };
};
function Preview({ event }: { event: EventPreview }) {
  const price = event.price.amount === null ? 'Price unavailable' : event.price.kind === 'free' ? 'Free' :
    `${event.price.kind === 'from' ? 'From ' : ''}UGX ${event.price.amount.toLocaleString('en-UG')}`;
  return <div className="space-y-2"><h3>{event.title}</h3><p>{event.description}</p>
    <p>{event.startsAt}{event.endsAt ? ` to ${event.endsAt}` : ''} · Kampala time</p>
    <p>{event.category.label} · {event.venue.name}, {event.venue.locality} · {price}</p>
    {event.organizer && <p>{event.organizer.name}</p>}
  </div>;
}

export function PublicEventWorkspace({ sourceId, revisionId, onChange }: { sourceId?: string; revisionId?: string; onChange?: () => void } = {}) {
  const confirm = useConfirmation();
  const [events, setEvents] = useState<{ id: string; title: string }[]>([]);
  const [selection, setSelected] = useState('');
  const selected = sourceId ?? selection;
  const [detail, setDetail] = useState<Detail | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const path = `public-events/${selected}/`;
  useEffect(() => {
    if (sourceId) return;
    const controller = new AbortController();
    api<{ events: typeof events }>('public-events/', 'GET', undefined, controller.signal)
      .then(data => setEvents(data.events)).catch(err => { if (!controller.signal.aborted) setError(String(err)); });
    return () => controller.abort();
  }, [refresh, sourceId]);
  useEffect(() => {
    setDetail(null);
    if (!selected) return;
    const controller = new AbortController();
    api<Detail>(path + (revisionId ? '?revision=' + revisionId : ''), 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setDetail(data); }).catch(err => { if (!controller.signal.aborted) setError(String(err)); });
    return () => controller.abort();
  }, [path, refresh, selected, revisionId]);

  async function send(event: FormEvent<HTMLFormElement>, fields: Record<string, unknown>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (['release', 'withdraw', 'approve', 'reject'].includes(String(fields.action)) && !await confirm({
      title: `Confirm ${fields.action}?`,
      description: 'This records a decision for the selected public event revision.',
      action: 'Confirm decision',
      dangerous: fields.action === 'withdraw',
    })) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await api<{ state: string }>(path, 'POST', {
        ...fields, request_id: crypto.randomUUID(), reason: form.get('reason'),
        ...(fields.action === 'prepare' ? {
          image: form.get('image') === 'on', review: { rights: form.get('rights'), privacy: form.get('privacy') },
        } : {}),
      });
      setNotice(`Private decision recorded: ${result.state}. Check synchronization for public delivery.`);
      setRefresh(value => value + 1);
      onChange?.();
    } catch (err) { setError(String(err)); }
    finally { setBusy(false); }
  }

  return <section className="panel space-y-4">
    <h1>Public event publication</h1>
    <p>Complete fresh verification in Account security before recording a publication decision.</p>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {!sourceId && <div>
      <label htmlFor="public-event-occurrence">Occurrence</label>
      <select id="public-event-occurrence" disabled={busy} value={selected} onChange={e => {
        setSelected(e.target.value); setError(''); setNotice('');
      }}>
        <option value="">Select an occurrence</option>
        {events.map(event => <option key={event.id} value={event.id}>{event.title}</option>)}
      </select>
    </div>}
    <button disabled={busy} onClick={() => setRefresh(value => value + 1)}>Refresh publication status</button>
    {selected && !detail && !error && <LoadingStatus>Loading publication…</LoadingStatus>}
    {detail && <>
      <p>Private stream sequence: {detail.synchronization.sequence}. Acknowledged: {detail.synchronization.acknowledged}.
        {detail.synchronization.dependency_changes_pending ? ' Source reconciliation pending.' : ''}
      </p>
      {detail.synchronization.acknowledged_at && <p>Last acknowledgement: {detail.synchronization.acknowledged_at}</p>}
      {detail.preview && <div className="space-y-3">
        <h2>Current source preview</h2><Preview event={detail.preview.snapshot.event}/>
        {detail.actions.includes('prepare') && <form className="space-y-3" onSubmit={event => void send(event, {
          action: 'prepare', source_digest: detail.preview?.source_digest,
        })}>
          <label>Reason<input name="reason" required maxLength={500}/></label>
          <label>Rights evidence<input name="rights" required maxLength={500}/></label>
          <label>Privacy evidence<input name="privacy" required maxLength={500}/></label>
          {detail.preview.image_available && <label><input name="image" type="checkbox"/> Include reviewed poster</label>}
          <button disabled={busy}>Prepare public revision</button>
        </form>}
      </div>}
      <h2>Revision history</h2>
      {detail.revisions.map(revision => {
        return <article key={revision.id} className="border-b pb-3 space-y-2">
          <h3>Revision {revision.number} · {revision.state}{detail.active === revision.id ? ' · active at source' : ''}</h3>
          <Preview event={revision.snapshot.event}/>
          <dl>
            <dt>Source digest</dt><dd><code>{revision.source_digest}</code></dd>
            <dt>Rights evidence</dt><dd>{revision.review.rights}</dd>
            <dt>Privacy evidence</dt><dd>{revision.review.privacy}</dd>
            {revision.snapshot.image && <><dt>Poster digest and size</dt>
              <dd><code>{revision.snapshot.image.sha256}</code> · {revision.snapshot.image.bytes} bytes</dd></>}
          </dl>
          {revision.snapshot.event.asset && <img alt={revision.snapshot.event.asset.alt} className="max-h-64"
            src={`/api/v1/admin/${path}preview/${revision.id}/image/`}/>}
          <PublicRevisionCheck stream="events" source={selected} revision={revision.id}/>
          <ol>{revision.history.map((entry, index) => <li key={index}>{entry.action} · {entry.created_at} · {entry.reason}</li>)}</ol>
          {revision.actions.map(action => <form key={action}
            onSubmit={event => void send(event, { action, revision: revision.id })}>
            <label>{action} reason<input name="reason" required maxLength={500}/></label>
            <button disabled={busy}>{action[0].toUpperCase() + action.slice(1)} revision</button>
          </form>)}
        </article>;
      })}
    </>}
  </section>;
}
