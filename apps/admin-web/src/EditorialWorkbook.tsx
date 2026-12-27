import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import { TableScroll } from './WorkspaceControls';

const route = 'issues/workbook/';
const download = '/api/v1/admin/' + route;
type Preview = {
  token: string | null;
  can_commit: boolean;
  issue_number: number | null;
  week_start: string | null;
  roster: number;
  previous_version: number | null;
  cover_name: string | null;
  feature_title: string | null;
  selections: { title: string; rank: number | null }[];
  teasers: number;
  checks: { sheet: string; row: number; level: string; message: string }[];
};

export function EditorialWorkbook({ onImported }: { onImported: (issue: string) => void }) {
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const previewButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (error && !busy && document.activeElement === document.body) previewButton.current?.focus();
  }, [error, busy]);

  async function run(mode: 'preview' | 'commit') {
    if (!file || (mode === 'commit' && (!preview?.token || !confirmed))) return;
    const body = new FormData();
    body.append('file', file);
    body.append('mode', mode);
    if (mode === 'commit' && preview?.token) {
      body.append('token', preview.token);
      body.append('confirm', 'yes');
    } else {
      setPreview(undefined);
      setConfirmed(false);
    }
    setBusy(true);
    setError('');
    try {
      if (mode === 'preview') setPreview(await api<Preview>(route, 'POST', body));
      else {
        const result = await api<{ issue: string }>(route, 'POST', body);
        setPreview(undefined);
        setConfirmed(false);
        onImported(result.issue);
      }
    } catch (reason) {
      if (mode === 'commit') {
        setPreview(undefined);
        setConfirmed(false);
        setError(String(reason) + ' Check the issue directory, then preview again before retrying.');
      } else {
        setError(String(reason));
      }
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel space-y-3">
    <h2>Editorial workbook</h2>
    <p id="editorial-workbook-help">Use the version 1 template or export an existing issue. Match verified occurrences by ID and revision.
      An import creates or replaces draft selections and requires independent editorial approval afterward.</p>
    <a href={download}>Download editorial template</a>
    <label>Editorial workbook <input type="file" accept=".xlsx" disabled={busy} aria-describedby={error ? 'editorial-workbook-help editorial-import-error' : 'editorial-workbook-help'}
      onChange={event => {
        setFile(event.target.files?.[0]);
        setPreview(undefined);
        setConfirmed(false);
        setError('');
      }}/></label>
    <button ref={previewButton} type="button" aria-describedby={error ? 'editorial-import-error' : undefined}
      disabled={!file || busy} onClick={() => void run('preview')}>Preview editorial workbook</button>
    {busy && <p role="status">Processing editorial workbook…</p>}
    {error && <p id="editorial-import-error" role="alert">{error}</p>}
    {preview && <>
      <p role="status">Issue {preview.issue_number ?? 'unresolved'} · {preview.week_start} · {preview.roster} roster entries · {preview.teasers} teasers</p>
      <p>{preview.previous_version === null ? 'Create a new issue' : `Replace draft selections in revision ${preview.previous_version}`}.
        {preview.cover_name && ` Cover: ${preview.cover_name}.`}
        {preview.feature_title && ` Feature: ${preview.feature_title}.`}</p>
      {preview.selections.length > 0 && <details><summary>Review reconciled roster</summary>
        <ul>{preview.selections.map((item, index) => <li key={index}>
          {item.title}{item.rank !== null && ` · Pick rank ${item.rank}`}
        </li>)}</ul>
      </details>}
      {preview.checks.length > 0 && <TableScroll label="Editorial workbook checks"><table>
        <caption>Editorial workbook checks</caption><thead><tr><th>Sheet</th><th>Row</th><th>Result</th></tr></thead>
        <tbody>{preview.checks.map((check, index) => <tr key={index}>
          <td>{check.sheet}</td><td>{check.row}</td><td>{check.level}: {check.message}</td>
        </tr>)}</tbody>
      </table></TableScroll>}
      {preview.can_commit && <>
        <label><input type="checkbox" disabled={busy} checked={confirmed}
          onChange={event => setConfirmed(event.target.checked)}/> I reviewed this workbook and confirm the draft import.</label>
        <button type="button" disabled={!confirmed || busy} onClick={() => void run('commit')}>Commit editorial draft</button>
      </>}
    </>}
  </section>;
}

export function EditorialWorkbookExport({ issue }: { issue: string }) {
  return <a href={download + '?issue=' + encodeURIComponent(issue)}>Export editable editorial workbook</a>;
}
