import { existsSync } from 'node:fs';
import { createMagazineAuthority, actions as magazineActions } from '../magazine/authority.ts';
import { randomUUID } from 'node:crypto';
import { createServer, type ServerResponse } from 'node:http';
import { z } from 'zod';
import { createAuthority } from '../connector/authority.ts';
import { assetDigest, snapshotSchema } from '../connector/protocol.ts';
import { actor, equal, jsonFile, loopback, magazinePaths, paths, readBody, staffPort } from './common.ts';

const edit = ['approve', 'reject', 'release', 'withdraw'] as const;
const allowed: Record<string, string[]> = {
  registrar: ['register', 'revise'], verifier: ['verify'], preparer: ['request'],
  publisher: [...edit], emergency: ['suspend', 'resume'],
};
const labels: Record<string, string> = {
  register: 'Register synthetic event', revise: 'Revise source', verify: 'Verify', request: 'Request publication',
  approve: 'Approve', reject: 'Reject', release: 'Release', withdraw: 'Withdraw', suspend: 'Emergency suspend', resume: 'Resume',
};
const escape = (value: unknown) => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]!);
const magazineLabels = {
  prepare: 'Prepare magazine edition', approve: 'Approve magazine edition', reject: 'Reject magazine edition',
  release: 'Release magazine edition', withdraw: 'Withdraw magazine edition', invalidate: 'Invalidate magazine rights or revision',
  suspend: 'Suspend magazine', resume: 'Resume magazine',
};
const id = 'demo-evening';
const staffPath = '/phase08d-staff';
const dependencies = (version: number) =>
  ({ event: version, occurrence: version, category: 1, venue: 1, organizer: 1, price: 1, media: 1 });

function page(res: ServerResponse, status: number, body: string) {
  res.writeHead(status, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    'X-Content-Type-Options': 'nosniff', 'X-Robots-Tag': 'noindex, nofollow' });
  res.end(`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <title>Synthetic publication staff</title><style>
    body{font:1rem/1.5 system-ui;background:#fbf8ef;color:#171715;margin:2rem auto;padding:0 1rem;max-width:68rem}
    section,article{border:1px solid #938b78;padding:1rem;margin:1rem 0;background:white}form{margin:.75rem 0}
    label,input,button{font:inherit}input,button{padding:.45rem}button{background:#ffd400;color:#171715}
    pre{white-space:pre-wrap;overflow-wrap:anywhere}input:focus,button:focus{outline:3px solid #143fa0;outline-offset:2px}
    </style><main><h1>Synthetic publication staff</h1>${body}</main></html>`);
}

function form(kind: string, csrf: string, number?: number) {
  const fields = kind === 'request' ?
    '<label>Replacement public title <input name="title"></label> <label>Replacement description <input name="description"></label> ' +
    '<label>Media rights reference <input name="rights" required></label> ' : '';
  return `<form method="post" action="${staffPath}/command">
    <input type="hidden" name="csrf" value="${csrf}"><input type="hidden" name="nonce" value="${randomUUID()}">
    <input type="hidden" name="kind" value="${kind}"><input type="hidden" name="number" value="${number ?? ''}">
    ${fields}<label>Reason <input name="reason" required maxlength="500"></label>
    <button>${labels[kind]}</button></form>`;
}

function demoSnapshot(version: number, date: string) {
  return snapshotSchema.parse({
    category: { id: 'demo-music', slug: 'demo-music', label: 'Demo music', description: 'Synthetic music events.' },
    event: {
      id, slug: id, title: version === 1 ? 'Synthetic Courtyard Session' : 'Revised Courtyard Session',
      description: 'An invented event for the isolated publication demonstration.',
      startsAt: `${date}T19:00:00+03:00`, endsAt: `${new Date(Date.parse(date) + 86_400_000).toISOString().slice(0, 10)}T00:30:00+03:00`,
      category: { slug: 'demo-music', label: 'Demo music' },
      venue: { name: 'Demo Courtyard', locality: 'Kampala' }, organizer: { name: 'Demo Collective' },
      address: null, price: { kind: 'free', amount: 0 },
      asset: { src: `/api/public/v1/assets/${id}/1/${assetDigest}`, alt: 'Synthetic sample image', width: 1, height: 1, type: 'image/png' },
    },
  });
}

export async function serveStaff(root: string, signal: AbortSignal) {
  const state = paths(root);
  const credentials = z.record(z.string(), z.string()).parse(jsonFile(state.credentials));
  const date = z.iso.date().parse(jsonFile(state.eventDate));
  const authority = createAuthority(state.source);
  const magazineState = magazinePaths(root);
  let magazine: ReturnType<typeof createMagazineAuthority> | undefined;
  if (existsSync(magazineState.key)) {
    try {
      magazine = createMagazineAuthority(magazineState.source, magazineState.derivatives, actor => authority.staffIdentity(actor));
    } catch { console.log('Magazine staff authority unavailable'); }
  }
  const issueDate = new Date(`${date}T12:00:00Z`);
  issueDate.setUTCDate(issueDate.getUTCDate() - (issueDate.getUTCDay() + 6) % 7);
  const sessions = new Map<string, { name: string; csrf: string; generation: number; expires: number }>();
  const formData = async (req: Parameters<typeof readBody>[0]) => new URLSearchParams(await readBody(req, 12_000));
  const redirect = (res: ServerResponse) => { res.writeHead(303, { Location: staffPath, 'Cache-Control': 'no-store' }); res.end(); };
  const server = createServer(async (req, res) => {
    try {
      if (req.headers.host !== `${loopback}:${staffPort}` && req.headers.host !== `localhost:${staffPort}`) return page(res, 404, '<p>Unavailable.</p>');
      const origin = `http://${req.headers.host}`;
      if (req.method === 'POST' && req.headers.origin !== origin) return page(res, 403, '<p>Request denied.</p>');
      const token = /(?:^|;\s*)phase08d=([a-f0-9-]{36})(?:;|$)/.exec(req.headers.cookie ?? '')?.[1];
      const session = token ? sessions.get(token) : undefined;
      const identity = session ? authority.staffIdentity(session.name) : undefined;
      const authenticated = session && identity?.active && session.generation === identity.generation && session.expires > Date.now();

      if (req.method === 'GET' && req.url === '/health') {
        res.writeHead(200, { 'Cache-Control': 'no-store', 'Content-Type': 'text/plain' });
        return res.end('ready');
      }
      if (req.method === 'GET' && req.url === '/') return redirect(res);
      if (req.method === 'POST' && req.url === `${staffPath}/login`) {
        const data = await formData(req);
        const name = actor(data.get('role') ?? '');
        const password = Object.hasOwn(credentials, name) ? credentials[name] : undefined;
        const user = authority.staffIdentity(name);
        if (!password || !user?.active || !equal(password, data.get('password') ?? '')) return page(res, 403, '<p>Sign-in denied.</p>');
        for (const [key, existing] of sessions) {
          if (existing.expires <= Date.now() || existing.name === name) sessions.delete(key);
        }
        if (token) sessions.delete(token);
        const key = randomUUID();
        sessions.set(key, { name, generation: user.generation, csrf: randomUUID(), expires: Date.now() + 60 * 60_000 });
        res.setHeader('Set-Cookie', `phase08d=${key}; HttpOnly; SameSite=Strict; Path=${staffPath}; Max-Age=3600`);
        return redirect(res);
      }
      if (req.method === 'GET' && req.url === staffPath && !authenticated) return page(res, 200,
        `<form method="post" action="${staffPath}/login"><label>Role <input name="role" required></label> ` +
        '<label>Password <input name="password" type="password" required></label> <button>Sign in</button></form>');
      if (!authenticated || !identity || !session) return page(res, 403, '<p>Request denied.</p>');

      if (req.method === 'POST') {
        const data = await formData(req);
        const current = authority.staffIdentity(session.name);
        if (!token || sessions.get(token) !== session || session.expires <= Date.now() ||
            !current?.active || current.generation !== session.generation ||
            !equal(session.csrf, data.get('csrf') ?? '')) return page(res, 403, '<p>Request denied.</p>');
        if (req.url === `${staffPath}/logout`) {
          if (token) sessions.delete(token);
          res.setHeader('Set-Cookie', `phase08d=; HttpOnly; SameSite=Strict; Path=${staffPath}; Max-Age=0`);
          return redirect(res);
        }
        const kind = data.get('kind') ?? '';
        if (req.url === `${staffPath}/magazine`) {
          const action = kind as keyof typeof magazineActions;
          if (!magazine || !Object.hasOwn(magazineActions, action) || magazineActions[action] !== identity.role) {
            return page(res, 403, '<p>Request denied.</p>');
          }
          magazine.command(session.name, z.uuid().parse(data.get('nonce')), action, data.get('reason') ?? '', {
            ordinal: z.coerce.number().int().nonnegative().parse(data.get('number')),
            date: issueDate.toISOString().slice(0, 10),
            includePdf: data.get('pdf') === 'yes',
            reviews: action === 'prepare' ? Object.fromEntries(
              ['privacy', 'rights', 'redistribution', 'accessibility'].map(name => [name, data.get(name)])) : undefined,
          });
          return redirect(res);
        }
        if (req.url !== `${staffPath}/command` || !allowed[identity.role]?.includes(kind)) return page(res, 403, '<p>Request denied.</p>');
        const number = Number(data.get('number'));
        const execute = (command: Parameters<typeof authority.command>[3]) =>
          authority.command(session.name, z.uuid().parse(data.get('nonce')), data.get('reason') ?? '', command);
        if (kind === 'register' || kind === 'revise') {
          const version = kind === 'register' ? 1 : number + 1;
          if (kind === 'revise' && authority.dashboard().sources[0]?.generation !== number) throw new Error('Stale revision');
          execute({ kind, id, publicDraft: demoSnapshot(version, date), dependencies: dependencies(version),
            privateRecord: 'SYNTHETIC_08D_PRIVATE_NOTE_AND_CONTACT' });
        } else if (kind === 'verify') {
          execute({ kind, id, generation: number });
        } else if (kind === 'request') {
          const title = data.get('title')?.trim();
          const description = data.get('description')?.trim();
          execute({ kind, id, generation: number, mediaRights: data.get('rights') ?? '',
            publicCopy: title || description ? { title: title ?? '', description: description ?? '' } : undefined });
        } else if (kind === 'suspend' || kind === 'resume') {
          execute({ kind });
        } else {
          execute({ kind: kind as typeof edit[number], id, revision: number });
        }
        return redirect(res);
      }
      if (req.method !== 'GET' || req.url !== staffPath) return page(res, 404, '<p>Unavailable.</p>');
      const domain = authority.dashboard();
      const role = identity.role;
      let status = 'waiting';
      try {
        const sync = z.object({ status: z.enum(['current', 'catching-up', 'unavailable']), checkedAt: z.number(),
          ack: z.object({ sequence: z.number() }).nullable() }).parse(jsonFile(state.status));
        status = Date.now() - sync.checkedAt > 5000 || sync.checkedAt > Date.now() ? 'unavailable' :
          sync.status === 'current' && sync.ack?.sequence !== domain.sequence ? 'catching-up' :
            `${sync.status} · acknowledged ${sync.ack?.sequence ?? 'none'}`;
      } catch {}
      const source = domain.sources[0];
      const show = (kind: string, number?: number) => allowed[role]?.includes(kind) ? form(kind, session.csrf, number) : '';
      const preview = (value: unknown) => `<details><summary>Review public fields</summary><pre>${escape(JSON.stringify(value, null, 2))}</pre></details>`;
      const candidates = domain.candidates.map(row => {
        const stateLabel = row.state === 'pending' ? 'Pending approval' : escape(row.state).replace(/^./, letter => letter.toUpperCase());
        const revision = Number(row.revision);
        const actions = row.state === 'pending' ? show('approve', revision) + show('reject', revision) :
          row.state === 'approved' ? show('release', revision) : '';
        return `<article><h3>${stateLabel} · revision ${revision}</h3><p>Snapshot digest ${escape(row.digest)}</p>
          ${preview({ data: JSON.parse(String(row.snapshot)), dependencies: JSON.parse(String(row.revisions)), replaces: row.replaces })}
          ${actions}${['pending', 'approved', 'published'].includes(String(row.state)) ? show('withdraw', revision) : ''}</article>`;
      }).join('');
      const history = domain.history.map(row => `<li>${escape(row.kind)} · ${escape(row.actor)} · ${escape(row.reason)}
        <details><summary>Decision evidence</summary><pre>${escape(row.result)}</pre></details></li>`).join('');
      function magazineForm(action: keyof typeof magazineActions, ordinal = 0) {
        if (magazineActions[action] !== role) return '';
        const reviews = action === 'prepare' ? ['Privacy', 'Rights', 'Redistribution', 'Accessibility'].map(name =>
          `<label>${name} evidence <input name="${name.toLowerCase()}" required maxlength="150"></label> `).join('') +
          '<label><input name="pdf" type="checkbox" value="yes"> Reviewed synthetic PDF</label> ' : '';
        return `<form method="post" action="${staffPath}/magazine">
          <input type="hidden" name="csrf" value="${session!.csrf}"><input type="hidden" name="nonce" value="${randomUUID()}">
          <input type="hidden" name="kind" value="${action}"><input type="hidden" name="number" value="${ordinal}">
          ${reviews}<label>Magazine reason <input name="reason" maxlength="500" required></label>
          <button>${magazineLabels[action]}</button></form>`;
      }
      const editions = magazine?.dashboard();
      let magazineStatus = 'waiting';
      if (editions) {
        try {
          const status = z.object({ status: z.enum(['current', 'catching-up', 'unavailable']), checkedAt: z.number(),
            ack: z.object({ sequence: z.number() }).nullable() }).parse(jsonFile(magazineState.status));
          magazineStatus = Date.now() - status.checkedAt > 5000 || status.checkedAt > Date.now() ? 'unavailable' :
            `${status.ack?.sequence === editions.sequence ? status.status : 'catching-up'} · acknowledged ${status.ack?.sequence ?? 'none'}`;
        } catch {}
      }
      const magazinePanel = editions ? `<section><h2>Synthetic magazine publication</h2>
        <p>Magazine synchronization ${escape(magazineStatus)}</p>
        ${magazineForm(editions.suspended ? 'resume' : 'suspend')}${magazineForm('prepare')}
        ${editions.versions.map(row => {
          const ordinal = Number(row.ordinal);
          return `<article><h3>Magazine revision ${ordinal} · ${escape(row.state)}</h3>
            <p>Binding digest ${escape(row.bound_digest)}</p>
            ${preview({ edition: JSON.parse(String(row.snapshot)), binding: JSON.parse(String(row.binding)) })}
            ${row.state === 'pending' ? magazineForm('approve', ordinal) + magazineForm('reject', ordinal) : ''}
            ${row.state === 'approved' ? magazineForm('release', ordinal) : ''}
            ${['pending', 'approved', 'released'].includes(String(row.state)) ? magazineForm('withdraw', ordinal) + magazineForm('invalidate', ordinal) : ''}
          </article>`;
        }).join('')}
        <h3>Magazine decision history</h3><ol>${editions.decisions.map(row => `<li>${escape(row.kind)} · ${escape(row.actor)} · ${escape(row.reason)}</li>`).join('')}</ol>
        </section>` : '';
      return page(res, 200, `<p>Signed in as ${escape(role)}</p>
        <form method="post" action="${staffPath}/logout"><input type="hidden" name="csrf" value="${session.csrf}"><button>Sign out</button></form>
        <section><h2>Synchronization</h2><p>${escape(status)}</p><p>${domain.suspended ? 'Emergency suspension active' : 'Publication enabled'}</p>
        ${domain.suspended ? show('resume') : show('suspend')}</section>
        <section><h2>${source?.ready ? 'Ready for publication' : 'Synthetic source'}</h2>
        ${source ? preview(source.snapshot) + show('revise', source.generation) + (!source.ready ? show('verify', source.generation) : show('request', source.generation)) : show('register')}</section>
        <section><h2>Publication revisions</h2>${candidates || '<p>No publication requests.</p>'}</section>
        <section><h2>Publication history</h2><ol>${history}</ol></section>${magazinePanel}`);
    } catch {
      return page(res, 409, `<p>Command unavailable or stale.</p><a href="${staffPath}">Return to publication queue</a>`);
    }
  });
  server.requestTimeout = 5000;
  try {
    await new Promise<void>((resolve, reject) => { server.once('error', reject); server.listen(staffPort, loopback, resolve); });
    if (!signal.aborted) await new Promise<void>(resolve => signal.addEventListener('abort', () => resolve(), { once: true }));
  } finally {
    await new Promise<void>(resolve => server.close(() => resolve()));
    magazine?.close();
    authority.close();
  }
}
