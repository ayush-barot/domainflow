import { useState, useEffect, useRef, type FormEvent } from 'react';

import WorkspaceNav, { NavIcon } from './WorkspaceNav';
import DnsRecords from './DnsRecords';
import DnsHealth from './DnsHealth';
import WorkspaceAnalytics from './WorkspaceAnalytics';
import NotificationsCenter from './NotificationsCenter';
import ActivityHistory from './ActivityHistory';
import DeveloperApiPanel from './DeveloperApiPanel';
import Billing from './Billing';
import AccountSettings, { type Account } from './AccountSettings';
import ConfirmDialog from './ConfirmDialog';
import { ReportAbuse } from './Abuse';

type Domain = { id: number; name: string; status: string; dns_active: boolean; created_at?: string | null };
type AuthMode = 'login' | 'register' | 'forgot' | 'reset' | 'verify';

function initialMode(): AuthMode {
  const path = window.location.pathname.replace(/\/$/, '');
  if (path === '/register') return 'register';
  if (path === '/forgot-password') return 'forgot';
  if (path === '/reset-password') return 'reset';
  if (path === '/verify-email') return 'verify';
  return 'login';
}

async function api<T>(path: string, token?: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    method,
    credentials: 'same-origin',
    headers: {
      ...(token ? { Authorization: 'Bearer ' + token } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(
      response.status === 401
        ? 'Invalid credentials or session expired. Sign in again.'
        : typeof payload?.detail === 'string'
          ? payload.detail
          : 'Request failed (' + response.status + ').',
    );
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

let inflightRefresh: Promise<{ access_token: string }> | null = null;

function refreshAccessToken(): Promise<{ access_token: string }> {
  if (!inflightRefresh) {
    inflightRefresh = api<{ access_token: string }>('/auth/refresh', undefined, 'POST').finally(() => {
      inflightRefresh = null;
    });
  }
  return inflightRefresh;
}

const workspaceEntries = [{"id":"workspace","label":"Overview","icon":"overview"},{"id":"reservations","label":"My domains","icon":"globe"},{"id":"analytics","label":"Analytics","icon":"chart"},{"id":"billing","label":"Billing","icon":"card"},{"id":"notifications","label":"Notifications","icon":"bell"},{"id":"activity","label":"Activity","icon":"activity"},{"id":"developer-api","label":"Developer API","icon":"code"},{"id":"security","label":"Settings","icon":"settings"},{"id":"support","label":"Help and support","icon":"help"}];
function currentView(){const hash=window.location.hash.slice(1);return workspaceEntries.some(item=>item.id===hash)?hash:'workspace';}
export default function Dashboard() {
  const [view,setView]=useState(currentView);
  const [palette,setPalette]=useState(false);
  const [query,setQuery]=useState('');
  const paletteRef=useRef<HTMLDialogElement>(null);
  const paletteTrigger=useRef<HTMLButtonElement>(null);
  useEffect(()=>{if(palette&&paletteRef.current&&!paletteRef.current.open)paletteRef.current.showModal();},[palette]);
  useEffect(()=>{const change=()=>setView(currentView());window.addEventListener('hashchange',change);return()=>window.removeEventListener('hashchange',change)},[]);
  useEffect(()=>{const shortcut=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();setPalette(v=>!v);setQuery('')}if(e.key==='Escape')setPalette(false)};window.addEventListener('keydown',shortcut);return()=>window.removeEventListener('keydown',shortcut)},[]);
  function openView(id:string){setView(id);window.location.hash=id;setPalette(false);setQuery('');}

  const [token, setToken] = useState('');
  const [account, setAccount] = useState<Account | null>(null);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [restoring, setRestoring] = useState(
    () => window.location.pathname.replace(/\/$/, '') === '/dashboard',
  );
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [recoveryToken, setRecoveryToken] = useState(
    () => new URLSearchParams(window.location.search).get('token') || '',
  );
  const [name, setName] = useState(() => {
    const v = new URLSearchParams(window.location.search).get('name') || '';
    return /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(v) ? v : '';
  });
  const [showPassword, setShowPassword] = useState(false);

  const [domainSearch, setDomainSearch] = useState('');
  const [sort, setSort] = useState('newest');
  const [domainPage, setDomainPage] = useState(0);
  const pageSize = 5;
  const filtered = domains
    .filter((d) => d.name.includes(domainSearch.trim().toLowerCase()))
    .sort((a, b) => (sort === 'name' ? a.name.localeCompare(b.name) : b.id - a.id));
  const pagedDomains = filtered.slice(domainPage * pageSize, (domainPage + 1) * pageSize);
  const [selected, setSelected] = useState<number | null>(null);
  const [releaseTarget, setReleaseTarget] = useState<Domain | null>(null);
  const [eventBump, setEventBump] = useState(0);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  function route(path: string) {
    window.history.replaceState(
      null,
      '',
      path + (name ? '?' + new URLSearchParams({ name }) : '') + (path === '/dashboard' && currentView() !== 'workspace' ? '#'+currentView() : ''),
    );
  }

  function switchMode(next: AuthMode) {
    setMode(next);
    setMessage('');
    setPassword('');
    setShowPassword(false);
    const map: Record<AuthMode, string> = {
      login: '/login',
      register: '/register',
      forgot: '/forgot-password',
      reset: '/reset-password',
      verify: '/verify-email',
    };
    route(map[next]);
  }

  useEffect(() => {
    const listener = (e: Event) => {
      const value = (e as CustomEvent<string>).detail;
      if (/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(value)) setName(value);
    };
    window.addEventListener('nexora:reserve', listener);
    return () => window.removeEventListener('nexora:reserve', listener);
  }, []);

  // Attempt secure HttpOnly cookie session restoration on /dashboard (and /login|/register) without localStorage.
  useEffect(() => {
    if (token || mode === 'forgot' || mode === 'reset' || mode === 'verify') {
      setRestoring(false);
      return;
    }
    let cancelled = false;
    async function restore() {
      try {
        const refreshed = await refreshAccessToken();
        const user = await api<Account>('/auth/me', refreshed.access_token);
        const list = await api<Domain[]>('/domains', refreshed.access_token);
        if (cancelled) return;
        setToken(refreshed.access_token);
        setAccount(user);
        setDomains(list);
        route('/dashboard');
      } catch {
        if (!cancelled && window.location.pathname.replace(/\/$/, '') === '/dashboard') {
          route('/login');
        }
      } finally {
        if (!cancelled) setRestoring(false);
      }
    }
    void restore();
    return () => {
      cancelled = true;
    };
  }, []);

  function clearLocalSession() {
    window.history.replaceState(null, '', '/login');
    setMode('login');
    setView('workspace');
    setPalette(false);
    setToken('');
    setAccount(null);
    setDomains([]);
    setSelected(null);
    setReleaseTarget(null);
    setPassword('');
    setMessage('');
  }

  async function logout() {
    await fetch('/api/v1/auth/logout', {
      method: 'POST',
      credentials: 'same-origin',
      headers: token ? { Authorization: 'Bearer ' + token } : {},
    }).catch(() => {});
    clearLocalSession();
  }

  useEffect(() => {
    if (!token) return;
    const timer = window.setTimeout(() => {
      void api<{ access_token: string }>('/auth/refresh', undefined, 'POST')
        .then((res) => setToken(res.access_token))
        .catch(() => clearLocalSession());
    }, 25 * 60 * 1000);
    return () => window.clearTimeout(timer);
  }, [token]);

  async function action(fn: () => Promise<void>) {
    setBusy(true);
    setMessage('');
    try {
      await fn();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Request failed.');
    } finally {
      setBusy(false);
    }
  }

  async function authenticate(e: FormEvent) {
    e.preventDefault();
    await action(async () => {
      const identifier = email.trim();
      const fullEmail = identifier.includes('@') ? identifier : identifier + '@gmail.com';
      if (mode === 'forgot' || mode === 'login' || mode === 'register') {
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(fullEmail) || !identifier || fullEmail.length > 254) throw new Error('Enter a valid Gmail username or full email address.');
      }
      if (mode === 'forgot') {
        const res = await api<{ message: string }>('/auth/forgot-password', undefined, 'POST', { email: fullEmail });
        setMessage(res.message);
        return;
      }
      if (mode === 'reset') {
        await api('/auth/reset-password', undefined, 'POST', { token: recoveryToken, new_password: password });
        setPassword('');
        setRecoveryToken('');
        setMode('login');
        route('/login');
        setMessage('Password reset complete. Sign in with your new password.');
        return;
      }
      if (mode === 'verify') {
        await api('/auth/verify-email/confirm', undefined, 'POST', { token: recoveryToken });
        setRecoveryToken('');
        setMode('login');
        route('/login');
        setMessage('Email verified. Sign in to continue.');
        return;
      }
      const result = await api<{ access_token: string }>('/auth/' + mode, undefined, 'POST', { email: fullEmail, password });
      const user = await api<Account>('/auth/me', result.access_token);
      const list = await api<Domain[]>('/domains', result.access_token);
      setToken(result.access_token);
      setAccount(user);
      setDomains(list);
      setPassword('');
      setShowPassword(false);
      route('/dashboard');
    });
  }

  async function claim(e: FormEvent) {
    e.preventDefault();
    await action(async () => {
      const domain = await api<Domain>('/domains', token, 'POST', { name });
      setDomains((old) => [...old, domain]);
      setName('');
      const nextUrl=new URL(window.location.href);
      nextUrl.searchParams.delete('name');
      window.history.replaceState(null,'',nextUrl.pathname+nextUrl.search+nextUrl.hash);
      setEventBump((v) => v + 1);
      setMessage('Name reserved in the local registry. DNS is not active.');
    });
  }

  async function confirmRelease() {
    if (!releaseTarget) return;
    const target = releaseTarget;
    await action(async () => {
      await api('/domains/' + target.id, token, 'DELETE');
      setDomains((old) => old.filter((d) => d.id !== target.id));
      if (selected === target.id) {
        setSelected(null);
      }
      setReleaseTarget(null);
      setEventBump((v) => v + 1);
      setMessage('Reservation released.');
    });
  }

  return (
    <div className={account ? 'app-shell' : 'auth-shell'}>
      {account && (
        <aside className="app-sidebar">
          <a href="/" className="brand">
            <img className="brandicon" src="/nexora.svg" alt="" /> nexora.
          </a>
          <span className="sidebar-caption">WORKSPACE</span>
          <WorkspaceNav entries={workspaceEntries}/>
          <div className="sidebar-status"><span className="status-indicator"/>Registry preview<small>Public DNS inactive</small></div>
          {account.is_admin && <a href="/admin">Admin console ↗</a>}
        </aside>
      )}
      <section className="workspace" id="workspace">
        <div className="workspace-toolbar"><div className="sectiontag">YOUR WORKSPACE {account&&<span> / {workspaceEntries.find(item=>item.id===view)?.label}</span>}</div>{account&&<button type="button" className="themebutton command-trigger" ref={paletteTrigger} onClick={()=>{setQuery('');setPalette(true)}}>Search workspace <kbd>Ctrl K</kbd></button>}</div>
        <h2>{account ? (view==='workspace'?'Manage your domains':workspaceEntries.find(item=>item.id===view)?.label) : 'Start your account'}</h2>
        <p className="muted">Development preview. Reservations are local; DNS changes are not published.</p>
        {!account ? (
          <div className="accountpanel">
            {restoring && <p role="status">Checking active session…</p>}
            <div className="tabs">
              <button type="button" disabled={busy} aria-pressed={mode === 'login'} onClick={() => switchMode('login')}>
                Sign in
              </button>
              <button
                type="button"
                disabled={busy}
                aria-pressed={mode === 'register'}
                onClick={() => switchMode('register')}
              >
                Create account
              </button>
              <button
                type="button"
                disabled={busy}
                aria-pressed={mode === 'forgot'}
                onClick={() => switchMode('forgot')}
              >
                Forgot password
              </button>
            </div>
            <form onSubmit={authenticate}>
              {(mode === 'login' || mode === 'register' || mode === 'forgot') && (
                <>
                  <label htmlFor="account-email">Gmail username or email</label>
                  <input
                    id="account-email"
                    type="text"
                    required
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    maxLength={254}
                    placeholder="Username or full email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                  <small className="muted">Gmail usernames automatically use @gmail.com. For other providers, enter the full email address.</small>
                </>
              )}
              {(mode === 'reset' || mode === 'verify') && (
                <>
                  <label htmlFor="recovery-token">Token</label>
                  <input
                    id="recovery-token"
                    required
                    minLength={16}
                    maxLength={256}
                    value={recoveryToken}
                    onChange={(e) => setRecoveryToken(e.target.value)}
                  />
                </>
              )}
              {(mode === 'login' || mode === 'register' || mode === 'reset') && (
                <>
                  <label htmlFor="account-password">
                    {mode === 'reset' ? 'New password (12–128 characters)' : 'Password (12–128 characters)'}
                  </label>
                  <input
                    id="account-password"
                    type={showPassword ? 'text' : 'password'}
                    required
                    minLength={12}
                    maxLength={128}
                    autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button type="button" className="themebutton" onClick={() => setShowPassword((v) => !v)}>
                    {showPassword ? 'Hide password' : 'Show password'}
                  </button>
                </>
              )}
              {mode === 'register' && (
                <p className="muted">
                  {password.length < 12 ? 'Use at least 12 characters.' : 'Minimum length met; use a unique password.'}
                </p>
              )}
              <button disabled={busy}>
                {busy
                  ? 'Working…'
                  : mode === 'login'
                    ? 'Sign in'
                    : mode === 'register'
                      ? 'Create account'
                      : mode === 'forgot'
                        ? 'Prepare recovery'
                        : mode === 'reset'
                          ? 'Reset password'
                          : 'Verify email'}
              </button>
            </form>
            <div className="searchchips">
              <button type="button" onClick={() => switchMode('reset')}>
                Have a reset token?
              </button>
              <button type="button" onClick={() => switchMode('verify')}>
                Verify email token
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="accountbar">
              <div>
                <strong>{account.display_name ? `${account.display_name} (${account.email})` : account.email}</strong>
                <p className="muted">
                  Signed in · access token in memory, HttpOnly refresh session ·{' '}
                  {account.email_verified ? 'Email verified' : 'Email unverified'}
                </p>
              </div>
              <button disabled={busy} onClick={() => void logout()}>
                Sign out
              </button>
            </div>
            <div hidden={view!=='workspace'} className="workspace-view"><div className="metrics overview-metrics">
              <article><NavIcon name="globe"/>
                <span className="muted">Reserved domains</span>
                <h3>{domains.length}</h3>
              </article>
              <article><NavIcon name="activity"/>
                <span className="muted">Live DNS</span>
                <h3>{domains.filter((d) => d.dns_active).length}</h3>
              </article>
              <article><NavIcon name="chart"/>
                <span className="muted">Available reservation quota</span>
                <h3>{Math.max(0, 5 - domains.length)}</h3><meter aria-label="Used reservation quota" min={0} max={5} value={Math.min(5,domains.length)}/>
              </article>
            </div>
            <div className="quick-actions" aria-label="Workspace quick actions">
              <a href="#reservations"><NavIcon name="globe"/><span><strong>Manage domains</strong><small>Reservations and DNS</small></span><span aria-hidden="true">↗</span></a>
              <a href="#analytics"><NavIcon name="chart"/><span><strong>Explore analytics</strong><small>Usage and record mix</small></span><span aria-hidden="true">↗</span></a>
              <a href="#developer-api"><NavIcon name="code"/><span><strong>Developer tools</strong><small>Manage API access</small></span><span aria-hidden="true">↗</span></a>
            </div>
            </div><div hidden={view!=='workspace'&&view!=='reservations'} className="workspace-view"><form className="accountpanel" onSubmit={claim}>
              <label htmlFor="claim-name">Reserve a name</label>
              <input
                id="claim-name"
                required
                maxLength={63}
                value={name}
                onChange={(e) => {const value=e.target.value;setName(value);const nextUrl=new URL(window.location.href);if(/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(value))nextUrl.searchParams.set('name',value);else nextUrl.searchParams.delete('name');window.history.replaceState(null,'',nextUrl.pathname+nextUrl.search+nextUrl.hash);}}
                placeholder="my-portfolio"
              />
              <button disabled={busy}>Reserve name</button>
            </form>
            <div className="domainlist" id="reservations">
              <h3>Your reservations</h3>
              <div className="registrytools">
                <label>
                  Search domains
                  <input
                    value={domainSearch}
                    onChange={(e) => {
                      setDomainSearch(e.target.value);
                      setDomainPage(0);
                    }}
                    placeholder="Search reserved names"
                  />
                </label>
                <label>
                  Sort by
                  <select
                    value={sort}
                    onChange={(e) => {
                      setSort(e.target.value);
                      setDomainPage(0);
                    }}
                  >
                    <option value="newest">Newest first</option>
                    <option value="name">Name A–Z</option>
                  </select>
                </label>
              </div>
              <div className="tablewrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Reserved at</th>
                      <th>DNS status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pagedDomains.length === 0 ? (
                      <tr>
                        <td colSpan={4}>{domains.length ? 'No matching reservations.' : 'No reservations yet.'}</td>
                      </tr>
                    ) : (
                      pagedDomains.map((d) => (
                        <tr className="domainrow" key={d.id}>
                          <td>
                            <strong>{d.name}</strong>
                          </td>
                          <td>{d.created_at ? new Date(d.created_at).toLocaleString() : 'Not available'}</td>
                          <td><span className={d.dns_active?"domain-status is-active":"domain-status"}>{d.dns_active ? 'Active' : 'Inactive · reserved'}</span></td>
                          <td>
                            <div className="domainactions">
                              <button
                                disabled={busy}
                                onClick={() => {
                                  setSelected(d.id);
                                  openView("reservations");
                                }}
                              >
                                Manage DNS
                              </button>
                              <button className="danger" disabled={busy} onClick={() => setReleaseTarget(d)}>
                                Release
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              {filtered.length > pageSize && (
                <div className="domainactions">
                  <button type="button" disabled={domainPage === 0} onClick={() => setDomainPage((p) => p - 1)}>
                    Previous
                  </button>
                  <span>
                    Page {domainPage + 1} of {Math.ceil(filtered.length / pageSize)}
                  </span>
                  <button
                    type="button"
                    disabled={(domainPage + 1) * pageSize >= filtered.length}
                    onClick={() => setDomainPage((p) => p + 1)}
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
            {selected !== null && (
              <>
                <DnsRecords key={selected} token={token} domainId={selected} />
                <DnsHealth key={selected} token={token} domainId={selected} />
              </>
            )}
            </div><div hidden={view!=='analytics'} className="workspace-view"><WorkspaceAnalytics token={token} domainCount={domains.length} /></div>
            <div hidden={view!=='notifications'} className="workspace-view"><NotificationsCenter token={token} refreshKey={eventBump} /></div>
            <div hidden={view!=='activity'} className="workspace-view"><ActivityHistory token={token} refreshKey={eventBump} /></div>
            <div hidden={view!=='developer-api'} className="workspace-view"><DeveloperApiPanel token={token} onChanged={() => setEventBump((v) => v + 1)} /></div>
            <div hidden={view!=='billing'} className="workspace-view"><Billing token={token} domainCount={domains.length} /></div>
            <div hidden={view!=='security'} className="workspace-view"><AccountSettings
              token={token}
              account={account}
              onAccountUpdate={setAccount}
              onTokenRotate={setToken}
              onLogoutAll={clearLocalSession}
            /></div>
            <div id="support" hidden={view!=='support'} className="workspace-view">
              <ReportAbuse token={token} />
            </div>
            {account.is_admin && (
              <p>
                <a className="navcta" href="/admin">
                  Open dedicated admin console ↗
                </a>
              </p>
            )}
          </>
        )}
        <p role="status" className="feedback">
          {message}
        </p>
        {account&&palette&&<dialog ref={paletteRef} className="command-palette" aria-label="Search workspace" onCancel={e=>{e.preventDefault();setPalette(false);paletteTrigger.current?.focus()}} onKeyDown={e=>{if(e.key==='Enter'){const first=workspaceEntries.find(item=>item.label.toLowerCase().includes(query.toLowerCase()));if(first){e.preventDefault();openView(first.id)}}}}><div className="command-header"><strong>Jump to a section</strong><button type="button" className="themebutton" onClick={()=>{setPalette(false);paletteTrigger.current?.focus()}}>Close</button></div><input autoFocus aria-label="Find workspace section" placeholder="Search sections…" value={query} onChange={e=>setQuery(e.target.value)}/><div className="command-results">{workspaceEntries.filter(item=>item.label.toLowerCase().includes(query.toLowerCase())).map(item=><button type="button" key={item.id} onClick={()=>openView(item.id)}><NavIcon name={item.icon}/>{item.label}<span>↵</span></button>)}{!workspaceEntries.some(item=>item.label.toLowerCase().includes(query.toLowerCase()))&&<p>No matching sections.</p>}</div></dialog>}
        <ConfirmDialog
          open={releaseTarget !== null}
          title="Release domain reservation"
          message={releaseTarget ? `Release ${releaseTarget.name} from your account?` : ''}
          confirmLabel="Confirm release"
          danger
          busy={busy}
          onConfirm={() => void confirmRelease()}
          onCancel={() => setReleaseTarget(null)}
        />
      </section>
    </div>
  );
}
