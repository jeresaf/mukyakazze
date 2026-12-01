import {useEffect, useId, useRef, useState, type FormEvent, type ReactNode} from 'react';
import {api, type Audit, type Session} from './api';
import {LoadingStatus} from './WorkspaceControls';

type Setup = {setup_key: string; account: string};
type FactorResult = {recovery_codes: string[]};
type Recovery = {id: string; email: string; expires_at: string};

function PasswordField({name = 'password', label = 'Password', fresh = false}) {
  return <label>{label}<input name={name} type="password" autoComplete={fresh ? 'new-password' : 'current-password'}
    minLength={fresh ? 12 : undefined} maxLength={1024} required /></label>;
}

function CodeField({recovery = false}: {recovery?: boolean}) {
  const instructions = useId();
  return <div><label>{recovery ? 'Recovery code' : 'Authenticator code'}
    <input name="code" autoComplete={recovery ? 'off' : 'one-time-code'} inputMode={recovery ? 'text' : 'numeric'}
      autoCapitalize="none" spellCheck={false} pattern={recovery ? '[0-9a-f]{24}' : '[0-9]{6}'}
      maxLength={recovery ? 24 : 6} aria-describedby={instructions} required />
  </label><p id={instructions} className="muted">
    {recovery ? 'Enter an unused 24-character recovery code.' : 'Enter the current six-digit code from your authenticator.'}
  </p></div>;
}

function ErrorMessage({error}: {error: string}) {
  return error ? <p className="error" role="alert">{error}</p> : null;
}

function SecurityForm({title, button, children, onSubmit}: {
  title?: string;
  button: string;
  children?: ReactNode;
  onSubmit: (body: Record<string, FormDataEntryValue>) => Promise<void>;
}) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const errorId = useId();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    form.reset();
    setError('');
    setBusy(true);
    try {
      await onSubmit(body);
    } catch (failure) {
      setError(String(failure));
    } finally {
      setBusy(false);
    }
  }
  return <form className="space-y-4" aria-describedby={error ? errorId : undefined} onSubmit={submit}>
    {title && <h2>{title}</h2>}
    {children}
    {error && <p id={errorId} className="error" role="alert">{error}</p>}
    {busy && <LoadingStatus>Checking your request…</LoadingStatus>}
    <button className="primary" disabled={busy}>{button}</button>
  </form>;
}

function AuthenticatorSetup({setup, complete}: {setup: Setup; complete: (codes: string[]) => void}) {
  return <SecurityForm title="Verify your authenticator" button="Verify and save" onSubmit={async body => {
    const result = await api<FactorResult>('auth/factor/', 'PUT', body);
    complete(result.recovery_codes);
  }}>
    <p>Add a time-based entry for {setup.account} in your authenticator app. Enter this setup key in the app.</p>
    <code className="block select-all break-all" aria-label="Authenticator setup key">{setup.setup_key}</code>
    <CodeField />
  </SecurityForm>;
}

export function RecoveryCodeList({codes, onDone}: {codes: string[]; onDone: () => void}) {
  return <section className="panel w-full max-w-md space-y-4">
    <h1>Save your recovery codes</h1>
    <p>Keep these codes in a private place. A code starts a recovery request that a security administrator must approve.</p>
    <ul className="space-y-1">{codes.map(code => <li key={code}><code className="select-all">{code}</code></li>)}</ul>
    <button className="primary" onClick={onDone}>Done</button>
  </section>;
}

export function SignIn({session, refresh, complete}: {
  session: Session; refresh: () => Promise<void>; complete: (codes: string[]) => void;
}) {
  const stage = session.security.stage;
  const heading = useRef<HTMLHeadingElement>(null);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [recover, setRecover] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (stage) heading.current?.focus();
  }, [stage]);
  async function restart() {
    setError('');
    try {
      await api('auth/logout/', 'POST');
      setSetup(null);
      setRecover(false);
      await refresh();
    } catch (failure) {
      setError(String(failure));
    }
  }
  return <section className="panel w-full max-w-md space-y-5">
    <h1 ref={heading} tabIndex={-1}>{stage ? 'Account verification' : 'Welcome back'}</h1>
    {!stage && <SecurityForm key="password" button="Sign in" onSubmit={async body => {
      await api('auth/login/', 'POST', body);
      await refresh();
    }}>
      <p className="muted">Sign in with your authorised staff account.</p>
      <label>Email address<input name="email" type="email" autoComplete="username" required /></label>
      <PasswordField />
    </SecurityForm>}
    {stage === 'challenge' && <SecurityForm key={recover ? 'recovery-code' : 'challenge'}
      button={recover ? 'Request recovery' : 'Verify and sign in'} onSubmit={async body => {
        await api(recover ? 'auth/recovery/' : 'auth/challenge/', 'POST', body);
        setRecover(false);
        await refresh();
      }}>
      <p className="muted">If verification has expired, return to sign in and start again.</p>
      <CodeField recovery={recover} />
      <button type="button" onClick={() => setRecover(!recover)}>
        {recover ? 'Use an authenticator code' : 'Use a recovery code'}
      </button>
    </SecurityForm>}
    {stage === 'recovery_pending' && <div className="space-y-4">
      <p role="status">A security administrator must verify your identity and approve this request within 30 minutes.</p>
      <button className="primary" onClick={() => void refresh()}>Check for approval</button>
    </div>}
    {(stage === 'enrollment' || stage === 'recovery_approved') && (setup ?
      <AuthenticatorSetup setup={setup} complete={complete} /> :
      <SecurityForm button="Set up authenticator" onSubmit={async body => {
        setSetup(await api<Setup>('auth/factor/', 'POST', body));
      }}>
        {stage === 'enrollment' && <label>Enrollment authorization
          <input name="authorization" autoComplete="off" autoCapitalize="none" spellCheck={false} required maxLength={43} />
        </label>}
      </SecurityForm>)}
    <ErrorMessage error={error} />
    {stage && <button onClick={() => void restart()}>Return to sign in</button>}
  </section>;
}

export function AccountSecurity({session, refresh, complete}: {
  session: Session; refresh: () => Promise<void>; complete: (codes: string[]) => void;
}) {
  const [setup, setSetup] = useState<Setup | null>(null);
  const [recoveries, setRecoveries] = useState<Recovery[] | null>(null);
  const [notices, setNotices] = useState<Audit[] | null>(null);
  const stepUp = session.security.step_up;
  const enrolled = session.security.enrolled;
  return <>
    <h1>Account security</h1>
    {enrolled && <section className="panel space-y-4">
      <SecurityForm title="Verify sensitive actions" button="Verify" onSubmit={async body => {
        await api('auth/step-up/', 'POST', body);
        await refresh();
      }}>
        <p>Enter your password and a fresh authenticator code to approve sensitive actions for five minutes.</p>
        <PasswordField /><CodeField />
      </SecurityForm>
      {stepUp && <p role="status">Verification active.</p>}
    </section>}
    {session.security.mode !== 'off' && (stepUp || (!enrolled && session.security.mode === 'enroll')) &&
      <section className="panel space-y-4">
        {setup ? <AuthenticatorSetup setup={setup} complete={complete} /> :
          <SecurityForm title={enrolled ? 'Replace authenticator' : 'Set up authenticator'} button="Get setup key"
            onSubmit={async body => setSetup(await api<Setup>('auth/factor/', 'POST', body))}>
            {!enrolled && <PasswordField />}
          </SecurityForm>}
        {stepUp && <SecurityForm title="Recovery codes" button="Generate new codes" onSubmit={async body => {
          const result = await api<FactorResult>('auth/recovery-codes/', 'POST', body);
          complete(result.recovery_codes);
        }}><p>Generating new codes expires your previous set and any open recovery requests.</p></SecurityForm>}
      </section>}
    {(!enrolled || stepUp) && <section className="panel">
      <SecurityForm title="Change password" button="Change password" onSubmit={async body => {
        await api('auth/password/', 'POST', body);
        await refresh();
      }}>
        <PasswordField label="Current password" /><PasswordField name="new_password" label="New password" fresh />
      </SecurityForm>
    </section>}
    {session.permissions.manage_accounts && stepUp && <section className="panel space-y-4">
      <SecurityForm title="Account recovery requests" button="Load pending requests" onSubmit={async () => {
        setRecoveries(await api<Recovery[]>('security/recovery/'));
      }}>
        <p>Verify the requester’s identity through your approved staff procedure before approving a request.</p>
      </SecurityForm>
      {recoveries?.length === 0 && <p role="status">No pending requests.</p>}
      {recoveries?.map(recovery => <div key={recovery.id} className="border-t pt-4">
        <SecurityForm button={`Approve recovery for ${recovery.email}`} onSubmit={async body => {
          await api(`security/recovery/${recovery.id}/`, 'POST', body);
          setRecoveries(rows => rows?.filter(row => row.id !== recovery.id) ?? null);
        }}>
          <p>{recovery.email} · Expires {new Date(recovery.expires_at).toLocaleString()}</p>
          <label className="flex gap-2 items-center"><input name="identity_verified" type="checkbox" required />Identity verified</label>
        </SecurityForm>
      </div>)}
    </section>}
    <section className="panel space-y-4">
      <SecurityForm title="Recent security activity" button="Load activity" onSubmit={async () => {
        setNotices(await api<Audit[]>('auth/notices/'));
      }} />
      {notices?.length === 0 && <p role="status">No recent security activity.</p>}
      {notices && notices.length > 0 && <ul>{notices.map(notice =>
        <li key={notice.id}>{notice.action.replaceAll('_', ' ')} · {new Date(notice.created_at).toLocaleString()}</li>)}</ul>}
    </section>
  </>;
}
