import {CombinedPublicationWorkspace} from './CombinedPublicationWorkspace';
import {PublicMagazineWorkspace} from './PublicMagazineWorkspace';
import {useEffect,useRef,useState,type FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import {api,type User,type Session,type Page,type Audit} from './api';
import './style.css';
import {Categories} from './Categories';
import {Directory} from './Directory';
import {MediaLibrary} from './MediaLibrary';
import {Events} from './Events';
import {PublicEventWorkspace} from './PublicEventWorkspace';
import {EventWorkbooks} from './EventWorkbooks';
import {Issues} from './Issues';
import {PublicationPermissions,PublicationWorkspace,ReceivedEditions} from './PublicationWorkspace';
import {WorkspaceNav,Overview,EventCalendar} from './Workspace';
import {Reports} from './Reports';
import {canLeaveEditorial} from './editorialNavigation';
import {AccountSecurity, RecoveryCodeList, SignIn} from './AccountSecurity';
import {Confirmations, TableScroll, useConfirmation} from './WorkspaceControls';
const roles=['Administrator','Collector','Verifier','Editor','Publisher'];
function App(){
 const main = useRef<HTMLElement>(null);
 const [navigationCount,setNavigationCount]=useState(0);
 const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
 function showRecoveryCodes(codes: string[]) { setRecoveryCodes(codes); void refresh(); }
 const [session,setSession]=useState<Session|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[screen,setScreen]=useState('Overview'),[nav,setNav]=useState(false),[createEvent,setCreateEvent]=useState(false);
 async function refresh(){try{setSession(await api<Session>('auth/session/'));setError('');}catch(e){setError(String(e));}finally{setLoading(false);}}
 useEffect(()=>{void refresh();},[]);
 useEffect(()=>{if(navigationCount)main.current?.focus();},[navigationCount]);
 useEffect(()=>{
   const title=loading?'Loading workspace':!session?'Workspace unavailable':
     recoveryCodes.length?'Save recovery codes':session.user?screen:session.security.stage?'Account verification':'Sign in';
   document.title=`${title} | MUKYAKAZZE`;
 },[loading,recoveryCodes.length,screen,session]);
 async function signOut(){if(!canLeaveEditorial())return;setBusy(true);try{await api('auth/logout/','POST');setScreen('Overview');setCreateEvent(false);setNav(false);await refresh();}catch(e){setError(String(e));}finally{setBusy(false);}}
 if(loading)return <main className="p-8"><p role="status">Loading workspace…</p></main>;
 if(!session)return <main className="p-8"><h1>Workspace unavailable</h1><p role="alert">{error}</p><button onClick={()=>void refresh()}>Retry</button></main>;
 if(!session.user || recoveryCodes.length)return <main className="min-h-screen flex flex-col">
   <header className="bg-ink text-brand p-6 font-black tracking-tight text-2xl">MUKYAKAZZE.</header>
   <div className="flex-1 grid place-items-center p-5">
     {recoveryCodes.length ? <RecoveryCodeList codes={recoveryCodes} onDone={()=>setRecoveryCodes([])} />
       : <SignIn session={session} refresh={refresh} complete={showRecoveryCodes} />}
   </div>
 </main>;
 const securityEnabled = session.security.mode !== 'off' || session.security.strong;
 const publicationAccess=session.permissions.prepare_magazine||session.permissions.authorize_magazine||session.permissions.release_magazine||session.permissions.distribute_magazine;
 const permitted=['Overview',...((session.permissions.event_publication||session.permissions.public_magazine)?['Public publication management']:[]),...(session.permissions.event_publication?['Public event publication']:[]),...(session.permissions.public_magazine?['Public magazine publication']:[]),...(publicationAccess?['Magazine publications']:[]),...(session.permissions.magazine_receipts?['Received editions']:[]),...(session.permissions.view_events&&session.permissions.manage_events?['Reports & analytics']:[]),...(session.permissions.view_issues?['Weekly issues & picks']:[]),...(session.permissions.manage_events&&session.permissions.create_events?['Excel import & export']:[]),...(session.permissions.view_events?['Events','Event calendar']:[]),...(session.permissions.view_events&&session.permissions.review_events?['Verification']:[]),...(session.permissions.view_media?['Media library']:[]),...(session.permissions.view_directory?['Locations','Venues','Promoters','Sponsors']:[]),...(session.permissions.view_categories?['Categories']:[]),...(session.permissions.manage_accounts?['Users & roles']:[]),...(securityEnabled?['Account security']:[]),...(session.permissions.view_audit?['Audit log']:[])];
 function navigate(next:string,create=false){if(!permitted.includes(next)||(next!==screen&&!canLeaveEditorial()))return;setCreateEvent(create);setScreen(next);setNav(false);setNavigationCount(count=>count+1);window.scrollTo(0,0);}
 return <PublicationPermissions.Provider value={session.permissions}><div className="workspace-shell"><a className="skip-link" href="#main-content">Skip to main content</a><WorkspaceNav permitted={permitted} screen={screen} onNavigate={navigate} mobileOpen={nav} onToggle={()=>setNav(!nav)}/><main className="workspace-main" id="main-content" ref={main} tabIndex={-1} aria-label={screen}><header className="workspace-header"><div><p className="eyebrow">ADMIN / {screen.toUpperCase()}</p><p className="workspace-account">{session.user.display_name||session.user.email} · {session.user.roles.join(', ')||'Recovery account'}</p></div><button disabled={busy} onClick={()=>void signOut()}>Sign out</button></header><div className="workspace-content space-y-5">{error&&<p role="alert" className="error">{error}</p>}{screen==='Public publication management'&&(session.permissions.event_publication||session.permissions.public_magazine)?<CombinedPublicationWorkspace/>:screen==='Public event publication'&&session.permissions.event_publication?<PublicEventWorkspace/>:screen==='Public magazine publication'&&session.permissions.public_magazine?<PublicMagazineWorkspace/>:screen==='Magazine publications'&&publicationAccess?<PublicationWorkspace/>:screen==='Received editions'&&session.permissions.magazine_receipts?<ReceivedEditions/>:screen==='Reports & analytics'&&session.permissions.view_events&&session.permissions.manage_events?<Reports/>:screen==='Weekly issues & picks'&&session.permissions.view_issues?<Issues canManage={session.permissions.manage_issues} canManageCustody={session.permissions.manage_custody}/>:screen==='Excel import & export'&&session.permissions.manage_events&&session.permissions.create_events?<EventWorkbooks/>:screen==='Event calendar'&&session.permissions.view_events?<EventCalendar onNavigate={navigate}/>:((screen==='Events'&&session.permissions.view_events)||(screen==='Verification'&&session.permissions.view_events&&session.permissions.review_events))?<Events key={screen} initialCreate={createEvent} reviewOnly={screen==='Verification'} permissions={session.permissions}/>:screen==='Media library'&&session.permissions.view_media?<MediaLibrary canManage={session.permissions.manage_media}/>:['Locations','Venues','Promoters','Sponsors'].includes(screen)&&session.permissions.view_directory?<Directory key={screen} screen={screen} canManage={session.permissions.manage_directory} privateAccess={session.permissions.view_private_contacts}/>:screen==='Categories'&&session.permissions.view_categories?<Categories canManage={session.permissions.manage_categories}/>:screen==='Users & roles'&&session.permissions.manage_accounts?<Users security={session.security} onSecurity={()=>navigate('Account security')}/>:screen==='Account security'&&securityEnabled?<AccountSecurity session={session} refresh={refresh} complete={showRecoveryCodes}/>:screen==='Audit log'&&session.permissions.view_audit?<AuditLog/>:<Overview permissions={session.permissions} onNavigate={navigate}/>}</div></main></div></PublicationPermissions.Provider>;
}
function Users({security, onSecurity}: {security: Session['security']; onSecurity: () => void}){
 const confirm = useConfirmation();
 const [authorization, setAuthorization] = useState<{email: string; authorization: string; expires_at: string}|null>(null);
 const [page,setPage]=useState(1),[data,setData]=useState<Page<User>|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[edit,setEdit]=useState<User|null>(null),[chosen,setChosen]=useState<string[]>(['Collector']);
 async function load(p=page){try{setData(await api<Page<User>>(`users/?page=${p}`));setPage(p);setError('');}catch(e){setError(String(e));}}
 useEffect(()=>{void load(1);},[]);
 async function create(e:FormEvent<HTMLFormElement>){e.preventDefault();const f=e.currentTarget,fd=new FormData(f);setBusy(true);setError('');try{await api('users/','POST',{email:fd.get('email'),display_name:fd.get('display_name'),password:fd.get('password'),roles:chosen});f.reset();setChosen(['Collector']);await load(1);}catch(e){setError(String(e));}finally{setBusy(false);}}
 async function change(e:FormEvent<HTMLFormElement>){e.preventDefault();if(!edit)return;setBusy(true);try{await api(`users/${edit.id}/`,'PATCH',{expected_version:edit.session_version,display_name:edit.display_name,is_active:edit.is_active,roles:edit.roles});setEdit(null);await load();}catch(e){setError(String(e));}finally{setBusy(false);}}
 async function revoke(u: User) {
   if (busy || !await confirm({title: 'Revoke staff sessions?',
     description: `${u.email} will need to sign in again on every device.`,
     action: 'Revoke sessions', dangerous: true})) return;
   setBusy(true);
   try {
     await api(`users/${u.id}/revoke/`, 'POST', {expected_version: u.session_version});
     await load();
   } catch (e) {
     setError(String(e));
   } finally {
     setBusy(false);
   }
 }
 async function authorize(u: User) {
   setBusy(true);setError('');setAuthorization(null);
   try {
     const result = await api<{authorization: string; expires_at: string}>(`users/${u.id}/enrollment/`, 'POST', {});
     setAuthorization({email: u.email, ...result});
     await load();
   } catch (e) { setError(String(e)); }
   finally { setBusy(false); }
 }
 return <><h1>Users & roles</h1>
 {security.mode !== 'off' && !security.step_up && <p>Account changes require fresh verification. <button onClick={onSecurity}>Open account security</button></p>}
 {authorization && <section className="panel space-y-3" aria-label="Enrollment authorization">
    <h2>Enrollment for {authorization.email}</h2>
    <p>Share this authorization privately with the verified account holder. It expires at {new Date(authorization.expires_at).toLocaleString()}.</p>
    <code className="block select-all break-all">{authorization.authorization}</code>
    <button onClick={()=>setAuthorization(null)}>Hide authorization</button>
 </section>}
 {error&&<p role="alert" className="error">{error}</p>}<form className="panel space-y-4" onSubmit={create}><h2>Create staff account</h2><div className="grid md:grid-cols-2 gap-4"><label>Display name<input name="display_name" required maxLength={150}/></label><label>Email address<input name="email" type="email" required/></label><label>Initial password<input name="password" type="password" autoComplete="new-password" minLength={12} required/></label></div><fieldset><legend>Roles</legend><div className="flex flex-wrap gap-3">{roles.map(r=><label className="flex items-center gap-2" key={r}><input type="checkbox" checked={chosen.includes(r)} onChange={e=>setChosen(old=>e.target.checked?[...old,r]:old.filter(x=>x!==r))}/>{r}</label>)}</div></fieldset><button className="primary" disabled={busy||!chosen.length}>Create account</button></form><section className="panel"><h2>Staff accounts</h2><TableScroll label="Staff accounts table"><table><caption className="sr-only">Staff accounts and actions</caption><thead><tr><th>Email</th><th>Roles</th><th>Status</th><th>Actions</th></tr></thead><tbody>{data?.results.map(u=><tr key={u.id}><td>{u.email}<br/><span className="muted">{u.display_name}</span></td><td>{u.roles.join(', ')||'—'}</td><td>{u.is_active?'Active':'Disabled'}</td><td><div className="flex gap-2"><button onClick={()=>setEdit({...u})}>Edit</button><button className="danger" aria-disabled={busy} onClick={()=>void revoke(u)}>Revoke sessions</button>{security.mode !== 'off' && security.step_up && u.is_active && <button disabled={busy} onClick={()=>void authorize(u)}>Authorize MFA setup</button>}</div></td></tr>)}</tbody></table></TableScroll><div className="flex flex-wrap gap-3 items-center mt-4"><button disabled={!data?.previous} onClick={()=>void load(page-1)}>Previous</button><span>Page {page} · {data?.count??'—'} accounts</span><button disabled={!data?.next} onClick={()=>void load(page+1)}>Next</button></div></section>{edit&&<form className="panel space-y-4" onSubmit={change}><h2>Edit {edit.email}</h2><label>Display name<input value={edit.display_name} onChange={e=>setEdit({...edit,display_name:e.target.value})}/></label><label className="flex items-center gap-2"><input type="checkbox" checked={edit.is_active} onChange={e=>setEdit({...edit,is_active:e.target.checked})}/>Active</label><fieldset><legend>Roles</legend>{roles.map(r=><label className="flex items-center gap-2" key={r}><input type="checkbox" checked={edit.roles.includes(r)} onChange={e=>setEdit({...edit,roles:e.target.checked?[...edit.roles,r]:edit.roles.filter(x=>x!==r)})}/>{r}</label>)}</fieldset><div className="flex gap-2"><button className="primary" disabled={busy||!edit.roles.length}>Save changes</button><button type="button" onClick={()=>setEdit(null)}>Cancel</button></div></form>}</>;
}
function AuditLog(){const [data,setData]=useState<Page<Audit>|null>(null),[error,setError]=useState(''),[page,setPage]=useState(1);async function load(p:number){try{setData(await api<Page<Audit>>(`audit/?page=${p}`));setPage(p);setError('');}catch(e){setError(String(e));}}useEffect(()=>{void load(1);},[]);return <><h1>Audit log</h1>{error&&<p role="alert" className="error">{error}</p>}<section className="panel"><TableScroll label="Audit log table"><table><caption className="sr-only">Security audit entries</caption><thead><tr><th>Time (Kampala)</th><th>Action</th><th>Actor ID</th><th>Target ID</th></tr></thead><tbody>{data?.results.map(a=><tr key={a.id}><td>{new Date(a.created_at).toLocaleString('en-GB',{timeZone:'Africa/Kampala'})}</td><td>{a.action}</td><td>{a.actor_id||'System'}</td><td>{a.target_id||'—'}</td></tr>)}</tbody></table></TableScroll><div className="flex flex-wrap gap-3 mt-4"><button disabled={!data?.previous} onClick={()=>void load(page-1)}>Previous</button><span>Page {page}</span><button disabled={!data?.next} onClick={()=>void load(page+1)}>Next</button></div></section></>;}
createRoot(document.getElementById('root')!).render(<Confirmations><App/></Confirmations>);
