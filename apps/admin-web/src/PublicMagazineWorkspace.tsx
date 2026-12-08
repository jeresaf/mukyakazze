import { useEffect, useState, type FormEvent } from 'react';
import { api } from './api';

const reviewFields = {
  rights: 'Media rights reference',
  privacy: 'Privacy review reference',
  redistribution: 'Redistribution approval reference',
  accessible_reading: 'Accessible reading review reference',
} as const;

type Issue = { id: string; number: number; week_start: string };
type History = { action: string; reason: string; actor_id: string | null; created_at: string };
type Revision = {
  id: string;
  snapshot_digest: string;
  rights_until: string;
  review: Record<keyof typeof reviewFields, string>;
  snapshot: {
    detail: { title: string; summary: string; cover: { alt: string; sha256: string; bytes: number } };
    reading: { sections: { heading: string; blocks: { kind: 'paragraph'; text: string }[] }[] };
  };
  history: History[];
};
type Detail = {
  actions: string[];
  active: string | null;
  suspended: boolean;
  synchronization: { sequence: number; acknowledged: number; acknowledged_at: string | null };
  renders: { id: string; job__issue_version: number; manifest_sha256: string }[];
  revisions: Revision[];
};

export function PublicMagazineWorkspace() {
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selected, select] = useState('');
  const [detail, setDetail] = useState<Detail>();
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const route = `issues/${selected}/public-magazine/`;

  useEffect(() => {
    const controller = new AbortController();
    api<{ issues: Issue[] }>('public-magazine/', 'GET', undefined, controller.signal)
      .then(data => setIssues(data.issues))
      .catch(reason => { if (!controller.signal.aborted) setError(String(reason)); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    api<Detail>(route, 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setDetail(data); })
      .catch(reason => { if (!controller.signal.aborted) setError(String(reason)); });
    return () => controller.abort();
  }, [route, selected, refresh]);

  async function submit(event: FormEvent<HTMLFormElement>, revision?: Revision) {
    event.preventDefault();
    const form = new FormData(event.currentTarget, (event.nativeEvent as SubmitEvent).submitter);
    const action = String(form.get('action'));
    const fields: Record<string, unknown> = {
      action, reason: form.get('reason'), request_id: crypto.randomUUID(),
    };
    if (action === 'prepare') {
      fields.custody = form.get('custody');
      fields.rights_until = new Date(String(form.get('rights_until'))).toISOString();
      fields.review = Object.fromEntries(Object.keys(reviewFields).map(key => [key, form.get(key)]));
    }
    if (revision) {
      fields.revision = revision.id;
      if (action === 'approve' || action === 'reject') fields.snapshot_digest = revision.snapshot_digest;
    }
    setBusy(true);
    setError('');
    setStatus('');
    try {
      await api(route, 'POST', fields);
      setStatus('Decision recorded. Check the public synchronization sequence.');
      setRefresh(value => value + 1);
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  const reasonInput = <label>Reason <input name="reason" maxLength={500} required /></label>;
  return <section className="panel space-y-4">
    <h1>Public magazine publication</h1>
    <p>Complete fresh verification in Account security before recording a decision.</p>
    <label>Weekly issue <select value={selected} disabled={busy} onChange={event => {
      select(event.target.value); setDetail(undefined); setError(''); setStatus('');
    }}>
      <option value="">Select a weekly issue</option>
      {issues.map(issue => <option key={issue.id} value={issue.id}>Edition {issue.number} · {issue.week_start}</option>)}
    </select></label>
    {error && <p role="alert">{error}</p>}
    {status && <p role="status">{status}</p>}
    {detail && <>
      <p>Public synchronization {detail.synchronization.acknowledged} of {detail.synchronization.sequence}
        {detail.suspended && ' · Suspended'}</p>
      <button type="button" disabled={busy} onClick={() => setRefresh(value => value + 1)}>Refresh publication status</button>
      {detail.actions.includes('prepare') && <form className="space-y-2" onSubmit={event => void submit(event)}>
        <h2>Prepare public review</h2>
        <label>Publication render <select name="custody" required>
          <option value="">Select a publication render</option>
          {detail.renders.map(render => <option key={render.id} value={render.id}>
            Editorial revision {render.job__issue_version} · {render.manifest_sha256.slice(0, 12)}
          </option>)}
        </select></label>
        {Object.entries(reviewFields).map(([name, label]) =>
          <label key={name}>{label} <input name={name} maxLength={500} required /></label>)}
        <label>Rights expiry (local time) <input type="datetime-local" name="rights_until" required /></label>
        {reasonInput}
        <button name="action" value="prepare" disabled={busy}>Prepare edition</button>
      </form>}
      {detail.actions.includes('suspend') && <form onSubmit={event => void submit(event)}>
        <h2>Emergency delivery controls</h2>
        {reasonInput}
        <button name="action" value={detail.suspended ? 'resume' : 'suspend'} disabled={busy}>
          {detail.suspended ? 'Resume magazine delivery' : 'Suspend magazine delivery'}
        </button>
      </form>}
      {detail.revisions.map(revision => {
        const prior = revision.history.at(-1)?.action;
        const actions = (prior === 'prepare' ? ['approve', 'reject'] : prior === 'approve' ? ['release'] :
          detail.active === revision.id ? ['withdraw'] : []).filter(action => detail.actions.includes(action));
        const { detail: copy, reading } = revision.snapshot;
        return <article className="panel space-y-2" key={revision.id}>
          <h2>{copy.title}</h2>
          <p>{copy.summary}</p>
          <img width={160} height={200} src={`/api/v1/admin/${route}${revision.id}/cover/`} alt={copy.cover.alt} />
          {reading.sections.map((section, index) => <section key={index}>
            <h3>{section.heading}</h3>
            {section.blocks.map((block, position) => <p key={position}>{block.text}</p>)}
          </section>)}
          <dl>
            <dt>Cover bytes</dt><dd>{copy.cover.bytes} · <code>{copy.cover.sha256}</code></dd>
            <dt>Reviewed edition digest</dt><dd><code>{revision.snapshot_digest}</code></dd>
            <dt>Rights expiry</dt><dd>{revision.rights_until}</dd>
            {Object.entries(revision.review).map(([key, value]) =>
              <div key={key}><dt>{reviewFields[key as keyof typeof reviewFields]}</dt><dd>{value}</dd></div>)}
          </dl>
          <h3>Decision history</h3>
          <ol>{revision.history.map(entry => <li key={entry.created_at}>
            {entry.action} · {entry.reason} · {entry.created_at}
          </li>)}</ol>
          {actions.length > 0 && <form onSubmit={event => void submit(event, revision)}>
            {reasonInput}
            {actions.map(action => <button name="action" value={action} disabled={busy} key={action}>
              {action[0].toUpperCase() + action.slice(1)} edition
            </button>)}
          </form>}
        </article>;
      })}
    </>}
  </section>;
}
