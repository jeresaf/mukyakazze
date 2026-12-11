import { PublicRevisionCheck } from './PublicRevisionCheck';
import { useEffect, useState, type FormEvent } from 'react';
import { api } from './api';
import { useConfirmation } from './WorkspaceControls';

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
    detail: { title: string; summary: string; download: { sha256: string } | null; cover: { alt: string; sha256: string; bytes: number } };
    reading: { sections: { heading: string; blocks: { kind: 'paragraph'; text: string }[] }[] };
  };
  history: History[];
  actions: string[];
  binding: { attempt: string; issueVersion: number; decision: string; manifest: string };
};
type Detail = {
  public_pdf_enabled: boolean;
  actions: string[];
  active: string | null;
  suspended: boolean;
  synchronization: { sequence: number; acknowledged: number; acknowledged_at: string | null };
  renders: { id: string; job__issue_version: number; manifest_sha256: string }[];
  revisions: Revision[];
};

export function PublicMagazineWorkspace({ sourceId, revisionId, onChange }: { sourceId?: string; revisionId?: string; onChange?: () => void } = {}) {
  const confirm = useConfirmation();
  const [issues, setIssues] = useState<Issue[]>([]);
  const [selection, select] = useState('');
  const selected = sourceId ?? selection;
  const [detail, setDetail] = useState<Detail>();
  const [refresh, setRefresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const route = `issues/${selected}/public-magazine/`;

  useEffect(() => {
    if (sourceId) return;
    const controller = new AbortController();
    api<{ issues: Issue[] }>('public-magazine/', 'GET', undefined, controller.signal)
      .then(data => setIssues(data.issues))
      .catch(reason => { if (!controller.signal.aborted) setError(String(reason)); });
    return () => controller.abort();
  }, [sourceId]);

  useEffect(() => {
    if (!selected) return;
    const controller = new AbortController();
    api<Detail>(route + (revisionId ? '?revision=' + revisionId : ''), 'GET', undefined, controller.signal)
      .then(data => { if (!controller.signal.aborted) setDetail(data); })
      .catch(reason => { if (!controller.signal.aborted) setError(String(reason)); });
    return () => controller.abort();
  }, [route, selected, refresh, revisionId]);

  async function submit(event: FormEvent<HTMLFormElement>, revision?: Revision) {
    event.preventDefault();
    const form = new FormData(event.currentTarget, (event.nativeEvent as SubmitEvent).submitter);
    const action = String(form.get('action'));
    const fields: Record<string, unknown> = {
      action, reason: form.get('reason'), request_id: crypto.randomUUID(),
    };
    if (action === 'prepare') {
      fields.custody = form.get('custody');
      if (form.get('include_pdf')) fields.include_pdf = true;
      fields.rights_until = new Date(String(form.get('rights_until'))).toISOString();
      fields.review = Object.fromEntries(Object.keys(reviewFields).map(key => [key, form.get(key)]));
    }
    if (revision) {
      fields.revision = revision.id;
      if (action === 'approve' || action === 'reject') fields.snapshot_digest = revision.snapshot_digest;
      if (action === 'approve' && revision.snapshot.detail.download) {
        fields.pdf_sha256 = String(form.get('pdf_sha256') ?? '').trim();
        if (fields.pdf_sha256 !== revision.snapshot.detail.download.sha256) {
          setError('Enter the SHA-256 of the exact public PDF you reviewed.');
          return;
        }
      }
    }
    if (action !== 'prepare' && !await confirm({
      title: `Confirm ${action}?`,
      description: 'This records a decision for public magazine delivery.',
      action: 'Confirm decision',
      dangerous: action === 'withdraw' || action === 'suspend',
    })) return;
    setBusy(true);
    setError('');
    setStatus('');
    try {
      await api(route, 'POST', fields);
      setStatus('Decision recorded. Check the public synchronization sequence.');
      setRefresh(value => value + 1);
      onChange?.();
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
    {!sourceId && <label>Weekly issue <select value={selected} disabled={busy} onChange={event => {
      select(event.target.value); setDetail(undefined); setError(''); setStatus('');
    }}>
      <option value="">Select a weekly issue</option>
      {issues.map(issue => <option key={issue.id} value={issue.id}>Edition {issue.number} · {issue.week_start}</option>)}
    </select></label>}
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
        {detail.public_pdf_enabled && <label><input name="include_pdf" type="checkbox" /> Generate a separate public PDF for review</label>}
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
        const { actions } = revision;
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
            <dt>Editorial revision and decision</dt><dd>{revision.binding.issueVersion} · {revision.binding.decision}</dd>
            <dt>Custody attempt</dt><dd>{revision.binding.attempt}</dd>
            <dt>Custody manifest</dt><dd><code>{revision.binding.manifest}</code></dd>
            <dt>Cover bytes</dt><dd>{copy.cover.bytes} · <code>{copy.cover.sha256}</code></dd>
            <dt>Reviewed edition digest</dt><dd><code>{revision.snapshot_digest}</code></dd>
            <dt>Rights expiry</dt><dd>{revision.rights_until}</dd>
            {Object.entries(revision.review).map(([key, value]) =>
              <div key={key}><dt>{reviewFields[key as keyof typeof reviewFields]}</dt><dd>{value}</dd></div>)}
          </dl>
          {copy.download && detail.public_pdf_enabled && <p>
            <a href={`/api/v1/admin/${route}${revision.id}/pdf/`}>Download exact public PDF for review</a> · SHA-256 <code>{copy.download.sha256}</code>
          </p>}
          <PublicRevisionCheck stream="magazine" source={selected} revision={revision.id}/>
          <h3>Decision history</h3>
          <ol>{revision.history.map(entry => <li key={entry.created_at}>
            {entry.action} · {entry.reason} · {entry.created_at}
          </li>)}</ol>
          {actions.length > 0 && <form onSubmit={event => void submit(event, revision)}>
            {reasonInput}
            {copy.download && actions.includes('approve') && <label>Reviewed public PDF SHA-256 <input name="pdf_sha256" maxLength={64} /></label>}
            {actions.map(action => <button name="action" value={action} disabled={busy} key={action}>
              {action[0].toUpperCase() + action.slice(1)} edition
            </button>)}
          </form>}
        </article>;
      })}
    </>}
  </section>;
}
