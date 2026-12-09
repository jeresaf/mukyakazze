import { useState } from 'react';
import { api } from './api';

const labels: Record<string, string> = {
  available: 'Reviewed copy is available on the public website.',
  different_revision: 'The website returned different public copy.',
  withdrawal_confirmed: 'This revision is no longer visible on the public website.',
  not_released: 'This candidate has no release decision.',
  not_visible: 'The website returned no edition or event.',
  unconfirmed: 'Public availability could not be confirmed.',
};

export function PublicRevisionCheck({ stream, source, revision }: {
  stream: 'events' | 'magazine'; source: string; revision: string;
}) {
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState('');
  async function check() {
    setChecking(true);
    try {
      const result = await api<{ status: string; checked_at: string }>(
        `publication-workspace/${stream}/${source}/${revision}/public/`,
      );
      setMessage(`${labels[result.status] ?? labels.unconfirmed} Checked ${new Date(result.checked_at).toLocaleTimeString()}.`);
    } catch {
      setMessage(labels.unconfirmed);
    } finally {
      setChecking(false);
    }
  }
  return <div>
    <button type="button" disabled={checking} onClick={() => void check()}>Check public availability</button>
    {message && <p role="status">{message}</p>}
  </div>;
}
