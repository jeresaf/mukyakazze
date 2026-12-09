import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api } from './api';
import { LoadingStatus, TableScroll } from './WorkspaceControls';
import { PublicEventWorkspace } from './PublicEventWorkspace';
import { PublicMagazineWorkspace } from './PublicMagazineWorkspace';

const labels = {
  preparation: 'Awaiting preparation',
  prepared: 'Prepared',
  awaiting_approval: 'Awaiting independent approval',
  approved: 'Approved, awaiting release',
  released: 'Released at source',
  rejected: 'Rejected',
  superseded: 'Superseded',
  withdrawn: 'Withdrawn or invalidated',
};
type Status = keyof typeof labels;
type Stream = 'events' | 'magazine';
type Statistics = {
  counts: Partial<Record<Status, number>>;
  synchronization: {
    sequence: number; acknowledged: number; acknowledged_at: string | null; pending: number;
    transport: string; suspended: boolean;
    active_revision: string | null;
  };
};
type Observation = { transport: string; projection: string; recovery: string; verified_at?: string | null; sequence?: number };
type Row = { source_id: string; id?: string; title: string; created_at?: string };
type Page = { rows: Row[]; page: number; has_next: boolean };
const names: Record<Stream, string> = { events: 'Events', magazine: 'Magazine' };

export function CombinedPublicationWorkspace() {
  const [overview, setOverview] = useState<Partial<Record<Stream, Statistics>>>();
  const [stream, setStream] = useState<Stream>();
  const [status, setStatus] = useState<Status>('preparation');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [queue, setQueue] = useState<Page>();
  const [error, setError] = useState('');
  const [observations, setObservations] = useState<Partial<Record<Stream, Observation>>>({});
  const [checking, setChecking] = useState<Stream>();
  const [selected, setSelected] = useState<Row>();
  const [refresh, setRefresh] = useState(0);
  const detail = useRef<HTMLHeadingElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const queueHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    const request = new AbortController();
    api<{ streams: Partial<Record<Stream, Statistics>> }>('publication-workspace/', 'GET', undefined, request.signal)
      .then(result => {
        if (request.signal.aborted) return;
        setOverview(result.streams);
        setStream(current => current && result.streams[current] ? current : result.streams.events ? 'events' : 'magazine');
      }).catch(reason => { if (!request.signal.aborted) setError(String(reason)); });
    return () => request.abort();
  }, [refresh]);

  useEffect(() => {
    if (!stream) return;
    const request = new AbortController();
    const params = new URLSearchParams({ stream, status, page: String(page), q: search });
    api<Page>('publication-workspace/?' + params, 'GET', undefined, request.signal)
      .then(result => { if (!request.signal.aborted) setQueue(result); })
      .catch(reason => { if (!request.signal.aborted) setError(String(reason)); });
    return () => request.abort();
  }, [stream, status, page, search, refresh]);

  useEffect(() => { if (selected) detail.current?.focus(); }, [selected]);

  function openQueue(nextStream: Stream, nextStatus: Status) {
    setQueue(undefined); setError(''); setStream(nextStream); setStatus(nextStatus); setPage(1); setSelected(undefined);
  }

  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get('search') ?? '').trim();
    if (value !== search || page !== 1) setQueue(undefined);
    setSearch(value); setPage(1); setSelected(undefined);
  }

  function changePage(target: number) {
    queueHeading.current?.focus();
    setError('');
    setSelected(undefined);
    setQueue(undefined);
    setPage(target);
  }

  async function observe(key: Stream) {
    setChecking(key);
    setError('');
    try {
      const value = await api<Observation>(`publication-workspace/${key}/projection/`);
      setObservations(current => ({ ...current, [key]: value }));
    } catch (reason) {
      setError(String(reason));
    } finally {
      setChecking(undefined);
    }
  }

  const reload = () => { setError(''); setRefresh(value => value + 1); };
  return <section className="space-y-4" aria-label="Public publication management">
    <div className="panel space-y-3">
      <h1>Public publication management</h1>
      <button type="button" onClick={reload}>Refresh publication overview</button>
      {error && <p role="alert">{error}</p>}
      {!overview && !error && <LoadingStatus>Loading publication overview…</LoadingStatus>}
      {overview && (Object.entries(overview) as [Stream, Statistics][]).map(([key, item]) => <section key={key} className="space-y-2">
        <h2>{names[key]}</h2>
        <div className="flex flex-wrap gap-2" role="group" aria-label={names[key] + ' queues'}>
          {(Object.entries(item.counts) as [Status, number][]).map(([state, count]) =>
            <button key={state} type="button" aria-pressed={stream === key && status === state}
              onClick={() => {
                if (stream !== key || status !== state || page !== 1) openQueue(key, state);
                queueHeading.current?.focus();
              }}>{labels[state]} ({count})</button>)}
        </div>
        <dl className="space-y-1">
          <div><dt>Source sequence</dt><dd>{item.synchronization.sequence}</dd></div>
          <div><dt>Authenticated acknowledgement</dt><dd>{item.synchronization.acknowledged}
            {' · '}{item.synchronization.acknowledged_at ?? 'No acknowledgement recorded'}</dd></div>
          <div><dt>Pending delivery</dt><dd>{item.synchronization.pending}</dd></div>
          <div><dt>Transport</dt><dd>{item.synchronization.transport === 'recent_acknowledgement' ? 'Recent acknowledgement' : 'Availability unconfirmed'}</dd></div>
          <div><dt>Source suspension</dt><dd>{item.synchronization.suspended ? 'Suspended at source' : 'Inactive'}</dd></div>
          {key === 'magazine' && <div><dt>Active revision at source</dt><dd>{item.synchronization.active_revision ?? 'None'}</dd></div>}
        </dl>
        <button type="button" disabled={Boolean(checking)} onClick={() => void observe(key)}>Check {names[key]} projection</button>
        {observations[key] && <p role="status">
          Last probe · Transport {observations[key]?.transport} · Projection {observations[key]?.projection}
          {' · '}Recovery {observations[key]?.recovery.replaceAll('_', ' ')}
          {observations[key]?.verified_at && ` · Verified watermark ${observations[key]?.verified_at}`}
          {observations[key]?.sequence !== undefined && ` · Applied sequence ${observations[key]?.sequence}`}
        </p>}

      </section>)}
    </div>
    {stream && <section aria-labelledby="publication-queue" className="panel space-y-3">
      <h2 tabIndex={-1} ref={queueHeading} id="publication-queue">{names[stream]} · {labels[status]}</h2>
      <form className="flex flex-wrap gap-2 items-end" onSubmit={find}>
        <label>Search by title<input name="search" defaultValue={search} maxLength={120}/></label>
        <button>Search queue</button>
      </form>
      {!queue && !error && <LoadingStatus>Loading publication queue…</LoadingStatus>}
      {queue && <>
        <p role="status">{queue.rows.length ? `Page ${queue.page} · ${queue.rows.length} results` : 'No matching candidates.'}</p>
        <TableScroll label="Publication queue results">
          <table>
            <caption className="sr-only">{names[stream]} publication queue</caption>
            <thead><tr><th scope="col">Title</th><th scope="col">Revision</th><th scope="col">Review</th></tr></thead>
            <tbody>{queue.rows.map(row => <tr key={row.id ?? row.source_id}>
              <td>{row.title || 'Untitled edition'}</td>
              <td>{row.id ? <code>{row.id}</code> : 'Awaiting preparation'}</td>
              <td><button type="button" aria-label={`Open ${row.title || 'edition'} for publication review`}
                onClick={event => { opener.current = event.currentTarget; setSelected(row); }}>Open</button></td>
            </tr>)}</tbody>
          </table>
        </TableScroll>
        <div className="flex gap-2" role="group" aria-label="Publication queue pages">
          <button type="button" disabled={page === 1} onClick={() => changePage(page - 1)}>Previous page</button>
          <button type="button" disabled={!queue.has_next} onClick={() => changePage(page + 1)}>Next page</button>
        </div>
      </>}
    </section>}
    {selected && <section className="space-y-2" aria-labelledby="publication-detail">
      <h2 ref={detail} tabIndex={-1} id="publication-detail">{selected.title || 'Edition details'}</h2>
      <button type="button" onClick={() => {
        setSelected(undefined);
        (opener.current?.isConnected ? opener.current : queueHeading.current)?.focus();
      }}>Close candidate</button>
      {stream === 'events'
        ? <PublicEventWorkspace key={selected.id ?? selected.source_id} sourceId={selected.source_id} revisionId={selected.id} onChange={reload}/>
        : <PublicMagazineWorkspace key={selected.id ?? selected.source_id} sourceId={selected.source_id} revisionId={selected.id} onChange={reload}/>}
    </section>}
  </section>;
}
