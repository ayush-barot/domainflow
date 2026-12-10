import { useEffect, useState, type FormEvent } from 'react';
import { Moderation } from './Abuse';
import { NavIcon } from './WorkspaceNav';
import ConfirmDialog from './ConfirmDialog';
import { request as billingRequest } from './managementApi';

type Analytics = {
  reservations: { date: string; count: number }[];
  monthly_reservations: { month: string; count: number }[];
  signups: { date: string; count: number }[];
  unknown_signup_dates_count: number;
  pending_records: number;
  pending_deletions: number;
  sync_errors: number;
  recent_sync_errors: {
    record_id: number;
    domain_id: number;
    domain_name: string;
    type: string;
    value: string;
    sync_error: string;
    updated_at: string;
  }[];
  open_reports: number;
};

type Stats = {
  users: number;
  active_users: number;
  suspended_users: number;
  domains: number;
  suspended_domains: number;
  live_dns: number;
  open_reports: number;
};

type UserRow = {
  id: number;
  email: string;
  display_name?: string | null;
  is_admin: boolean;
  is_active: boolean;
  email_verified: boolean;
  created_at?: string | null;
};

type UserDetail = UserRow & {
  active_sessions: number;
  domains: { id: number; name: string; created_at: string; suspended: boolean; suspended_reason?: string | null }[];
  audit: { id: number; actor_id: number; action: string; note: string; created_at: string }[];
};

type DomainRow = {
  id: number;
  name: string;
  owner_id: number;
  owner_email: string;
  created_at: string;
  dns_active: boolean;
  suspended: boolean;
  suspended_reason?: string | null;
  suspended_at?: string | null;
};

export default function Admin({ token }: { token: string }) {
  const [paypalBusy, setPaypalBusy] = useState(false);
  const [paypalResult, setPaypalResult] = useState<string>('');
  async function verifyPayPal() {
    setPaypalBusy(true); setPaypalResult('');
    try {
      const status = await billingRequest<{connected:boolean}>(token, '/billing/paypal/status');
      const result = await billingRequest<{plans: Record<string,{configured:boolean;verified?:boolean}>}>(token, '/billing/paypal/plans/status');
      setPaypalResult(`Sandbox connection: ${status.connected ? 'Verified' : 'Not verified'}. ` + ['pro','business'].map(code => `${code}: ${result.plans[code]?.verified ? 'Verified' : result.plans[code]?.configured ? 'Verification failed' : 'Not configured'}`).join(' · '));
    } catch (e) { setPaypalResult(e instanceof Error ? e.message : 'Verification failed.'); }
    finally { setPaypalBusy(false); }
  }
  const [checkoutBusy,setCheckoutBusy] = useState(false);
  const [checkoutLink,setCheckoutLink] = useState('');
  const [checkoutMessage,setCheckoutMessage] = useState('');
  const [checkoutAttempt,setCheckoutAttempt] = useState<{code:string;id:string}|null>(null);
  async function testCheckout(code:'pro'|'business', fresh = false) {
    setCheckoutBusy(true); setCheckoutLink(''); setCheckoutMessage('');
    const id = !fresh && checkoutAttempt?.code === code ? checkoutAttempt.id : crypto.randomUUID();
    setCheckoutAttempt({code,id});
    try {
      const result = await billingRequest<{approval_url:string;subscription_id:string}>(token, '/billing/paypal/checkout-test','POST',{plan_code:code,request_id:id});
      setCheckoutLink(result.approval_url); setCheckoutMessage('Sandbox subscription: '+result.subscription_id+'. No local plan activation.');
    } catch(e) {setCheckoutMessage(e instanceof Error ? e.message : 'Checkout test failed.');}
    finally {setCheckoutBusy(false);}
  }
  const [stats, setStats] = useState<Stats | null>(null);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [domains, setDomains] = useState<DomainRow[]>([]);
  const [search, setSearch] = useState('');
  const [queryText, setQueryText] = useState('');
  const [roleFilter, setRoleFilter] = useState<'all' | 'admin' | 'user'>('all');
  const [userStatusFilter, setUserStatusFilter] = useState<'all' | 'active' | 'suspended'>('all');
  const [domainStatusFilter, setDomainStatusFilter] = useState<'all' | 'active' | 'suspended'>('all');

  const [userPage, setUserPage] = useState(0);
  const [domainPage, setDomainPage] = useState(0);
  const [days, setDays] = useState(30);
  const [series,setSeries]=useState<'reservations'|'signups'>('reservations');
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [selectedUser, setSelectedUser] = useState<UserDetail | null>(null);

  const [userActionTarget, setUserActionTarget] = useState<UserRow | null>(null);
  const [domainActionTarget, setDomainActionTarget] = useState<DomainRow | null>(null);
  const [moderationNote, setModerationNote] = useState('');

  const [exporting, setExporting] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    async function get<T>(path: string): Promise<T> {
      const r = await fetch('/api/v1/admin/' + path, {
        headers: { Authorization: 'Bearer ' + token },
        signal: controller.signal,
      });
      if (!r.ok) {
        throw new Error(
          r.status === 403
            ? 'Administrator access required.'
            : r.status === 401
              ? 'Session expired. Sign in again.'
              : 'Unable to load admin data.',
        );
      }
      return r.json() as Promise<T>;
    }
    setLoading(true);
    setError('');
    setStats(null);
    setUsers([]);
    setDomains([]);
    const uQuery =
      '?offset=' +
      userPage * 25 +
      '&limit=26&q=' +
      encodeURIComponent(queryText) +
      '&role=' +
      roleFilter +
      '&status=' +
      userStatusFilter;
    const dQuery =
      '?offset=' +
      domainPage * 25 +
      '&limit=26&q=' +
      encodeURIComponent(queryText) +
      '&status=' +
      domainStatusFilter;
    Promise.all([get<Stats>('stats'), get<UserRow[]>('users' + uQuery), get<DomainRow[]>('domains' + dQuery)])
      .then(([s, u, d]) => {
        if (!controller.signal.aborted) {
          setStats(s);
          setUsers(u);
          setDomains(d);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e instanceof Error ? e.message : 'Request failed.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token, userPage, domainPage, revision, queryText, roleFilter, userStatusFilter, domainStatusFilter]);

  useEffect(() => {
    const c = new AbortController();
    setAnalytics(null);
    fetch('/api/v1/admin/analytics?days=' + days, {
      headers: { Authorization: 'Bearer ' + token },
      signal: c.signal,
    })
      .then(async (r) => {
        if (!r.ok) throw Error('Analytics unavailable');
        return r.json() as Promise<Analytics>;
      })
      .then((a) => {
        if (!c.signal.aborted) setAnalytics(a);
      })
      .catch(() => {});
    return () => c.abort();
  }, [token, days, revision]);

  async function inspectUser(userId: number) {
    setError('');
    try {
      const r = await fetch('/api/v1/admin/users/' + userId, { headers: { Authorization: 'Bearer ' + token } });
      if (!r.ok) throw new Error('Unable to load user details.');
      setSelectedUser((await r.json()) as UserDetail);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to load user details.');
    }
  }

  async function confirmUserStatus() {
    if (!userActionTarget) return;
    setActionBusy(true);
    setError('');
    setStatusMessage('');
    try {
      const nextActive = !userActionTarget.is_active;
      const r = await fetch('/api/v1/admin/users/' + userActionTarget.id + '/status', {
        method: 'PATCH',
        headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          is_active: nextActive,
          note: moderationNote.trim() || (nextActive ? 'Account reactivated by admin' : 'Account suspended by admin'),
        }),
      });
      const payload = await r.json().catch(() => null);
      if (!r.ok) throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Unable to update user status.');
      setStatusMessage(`User ${userActionTarget.email} ${nextActive ? 'activated' : 'suspended'}.`);
      setUserActionTarget(null);
      setModerationNote('');
      setRevision((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to update user status.');
    } finally {
      setActionBusy(false);
    }
  }

  async function confirmDomainModeration() {
    if (!domainActionTarget) return;
    setActionBusy(true);
    setError('');
    setStatusMessage('');
    try {
      const nextSuspended = !domainActionTarget.suspended;
      const r = await fetch('/api/v1/admin/domains/' + domainActionTarget.id + '/moderation', {
        method: 'PATCH',
        headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          suspended: nextSuspended,
          reason: moderationNote.trim() || (nextSuspended ? 'Suspended by moderation' : 'Restored by moderation'),
        }),
      });
      const payload = await r.json().catch(() => null);
      if (!r.ok) throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Unable to moderate domain.');
      setStatusMessage(`Domain ${domainActionTarget.name} ${nextSuspended ? 'suspended' : 'restored'}.`);
      setDomainActionTarget(null);
      setModerationNote('');
      setRevision((v) => v + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to moderate domain.');
    } finally {
      setActionBusy(false);
    }
  }

  async function exportCsv(registry: 'users' | 'domains') {
    setExporting(true);
    setError('');
    try {
      const r = await fetch('/api/v1/admin/export/' + registry, {
        headers: { Authorization: 'Bearer ' + token },
        cache: 'no-store',
      });
      if (!r.ok) throw Error('Export failed.');
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'nexora-' + registry + '.csv';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Export failed.');
    } finally {
      setExporting(false);
    }
  }

  function pagination(page: number, setPage: (n: number) => void, length: number) {
    return (
      <div className="domainactions">
        <button disabled={loading || page === 0} onClick={() => setPage(page - 1)}>
          Previous
        </button>
        <span>Page {page + 1}</span>
        <button disabled={loading || length <= 25} onClick={() => setPage(page + 1)}>
          Next
        </button>
      </div>
    );
  }

  function submitSearch(e: FormEvent) {
    e.preventDefault();
    setUserPage(0);
    setDomainPage(0);
    setQueryText(search);
  }

  return (
    <section className="adminpanel">
      <div className="accountbar">
        <div>
          <div className="sectiontag">OPERATOR CONSOLE</div>
          <h2>Platform administration</h2>
        </div>
        <button disabled={loading} onClick={() => setRevision((v) => v + 1)}>
          Refresh
        </button>
      </div>
      <p className="muted">
        Registry overview, account activation/suspension, domain moderation, DNS queue monitoring, and abuse review. Public DNS publishing remains disabled.
      </p>

      <section className="accountpanel"><h3>PayPal sandbox verification</h3><p className="muted">Read-only check of API connectivity and subscription pricing. Payments remain disabled.</p><button type="button" disabled={paypalBusy} onClick={()=>void verifyPayPal()}>{paypalBusy ? "Checking…" : "Verify PayPal sandbox"}</button>{paypalResult && <p role="status">{paypalResult}</p>}</section>
      <section className="accountpanel"><h3>Sandbox checkout smoke test</h3><p className="muted">Operator-only approval test. Use a sandbox buyer. No activation or paid entitlements.</p><button type="button" disabled={checkoutBusy} onClick={()=>void testCheckout('pro')}>Test Pro checkout</button> <button type="button" disabled={checkoutBusy} onClick={()=>void testCheckout('business')}>Test Business checkout</button>{checkoutMessage && <p role="status">{checkoutMessage}</p>}{checkoutLink && <><a href={checkoutLink} target="_blank" rel="noopener noreferrer">Open PayPal sandbox approval ↗</a><p className="muted">If approval failed, check the merchant subscription list before creating another test.</p>{checkoutAttempt && <button type="button" disabled={checkoutBusy} onClick={()=>{if(window.confirm('Confirm the previous sandbox subscription is not active before creating another test.'))void testCheckout(checkoutAttempt.code === 'business' ? 'business' : 'pro', true);}}>Start fresh sandbox checkout</button>}</>}</section>
      {loading && <p role="status">Loading registry…</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {statusMessage && <p role="status">{statusMessage}</p>}

      {stats && (
        <>
          <div className="admin-overview-grid">
            {[
              {label:'Registered users',value:stats.users,detail:stats.active_users+' active · '+stats.suspended_users+' suspended',icon:'users',target:'admin-users'},
              {label:'Reserved domains',value:stats.domains,detail:stats.suspended_domains+' suspended',icon:'globe',target:'admin-domains'},
              {label:'Open abuse reports',value:stats.open_reports,detail:'Review moderation queue',icon:'shield',target:'admin-moderation'},
              {label:'Live DNS',value:stats.live_dns,detail:'Public publishing disabled',icon:'activity',target:'admin-analytics'}
            ].map(item=><a className="admin-stat" href={'#'+item.target} key={item.label}><div><NavIcon name={item.icon}/><span aria-hidden="true">↗</span></div><span className="muted">{item.label}</span><strong>{item.value}</strong><small>{item.detail}</small></a>)}
          </div>
          <section id="admin-analytics" className="management">
            <h3>Registry analytics &amp; DNS queue</h3>
            <label>
              Period{' '}
              <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {[7, 30, 90].map((n) => (
                  <option key={n} value={n}>
                    Last {n} days
                  </option>
                ))}
              </select>
            </label>
            <p className="muted">
              Daily and monthly reservation counts reflect currently reserved names (UTC). Historical signup timestamps that were never recorded remain unknown.
            </p>
            {analytics ? (
              <>
                <div className="metrics adminmetrics">
                  {[
                    ['Pending records', analytics.pending_records],
                    ['Pending deletions', analytics.pending_deletions],
                    ['Sync errors', analytics.sync_errors],
                  ].map(([label, n]) => (
                    <article key={label}>
                      <span>{label}</span>
                      <h3>{n}</h3>
                    </article>
                  ))}
                </div>
                <article className="admin-trend">
                  <div className="chart-heading"><div><span className="sectiontag">REGISTRY ACTIVITY</span><h4>{series==='reservations'?'Reservation volume':'Recorded signups'}</h4></div><div className="chart-toggle" aria-label="Trend series"><button type="button" aria-pressed={series==='reservations'} onClick={()=>setSeries('reservations')}>Reservations</button><button type="button" aria-pressed={series==='signups'} onClick={()=>setSeries('signups')}>Signups</button></div></div>
                  <div className="admin-trend-total"><strong>{analytics[series].reduce((sum,row)=>sum+row.count,0)}</strong><span> · last {days} days</span></div>
                  <svg className="admin-trend-svg" viewBox="0 0 640 180" role="img" aria-label={series+' by date, last '+days+' days'}>
                    {[20,60,100,140].map(y=><line key={y} x1="10" x2="630" y1={y} y2={y} className="trend-gridline"/>)}
                    {analytics[series].map((row,i)=>{const max=Math.max(1,...analytics[series].map(v=>v.count));const step=620/Math.max(1,analytics[series].length);const height=120*row.count/max;return <rect key={row.date} x={10+i*step+step*.15} y={140-height} width={Math.max(1,step*.7)} height={Math.max(0,height)} rx="2" className="trend-bar"><title>{row.date}: {row.count}</title></rect>})}
                    <text x="10" y="167" className="trend-label">{analytics[series][0]?.date||'No data'}</text><text x="630" y="167" textAnchor="end" className="trend-label">{analytics[series].at(-1)?.date||''}</text>
                  </svg>
                  <p className="muted">Recorded data only · UTC · reservations reflect currently owned names.</p>
                </article>
                {analytics.unknown_signup_dates_count > 0 && (
                  <p className="muted">
                    Legacy accounts without recorded signup timestamp: {analytics.unknown_signup_dates_count} (not fabricated in trend data).
                  </p>
                )}
                {analytics.monthly_reservations.length > 0 && (
                  <div className="tablewrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Month (UTC)</th>
                          <th>Active reservations</th>
                        </tr>
                      </thead>
                      <tbody>
                        {analytics.monthly_reservations.map((m) => (
                          <tr key={m.month}>
                            <td>{m.month}</td>
                            <td>{m.count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <div className="tablewrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Date (UTC)</th>
                        <th>Reservations</th>
                        <th>Recorded signups</th>
                        <th>Relative volume</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analytics.reservations.map((d, idx) => (
                        <tr key={d.date}>
                          <td>{d.date}</td>
                          <td>{d.count}</td>
                          <td>{analytics.signups[idx]?.count ?? 0}</td>
                          <td>
                            <meter min={0} max={Math.max(1, ...analytics.reservations.map((v) => v.count))} value={d.count} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {analytics.recent_sync_errors.length > 0 && (
                  <>
                    <h4>Recent DNS synchronization errors</h4>
                    <div className="tablewrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Domain</th>
                            <th>Record</th>
                            <th>Error</th>
                            <th>Updated</th>
                          </tr>
                        </thead>
                        <tbody>
                          {analytics.recent_sync_errors.map((err) => (
                            <tr key={err.record_id}>
                              <td>{err.domain_name}</td>
                              <td>
                                {err.type} · {err.value}
                              </td>
                              <td className="error">{err.sync_error}</td>
                              <td>{new Date(err.updated_at).toLocaleString()}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </>
            ) : (
              <p>Analytics loading or unavailable.</p>
            )}
          </section>

          <form className="accountpanel" onSubmit={submitSearch}>
            <label htmlFor="registry-search">Search users or domains</label>
            <input
              id="registry-search"
              maxLength={254}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Email, display name, or domain name"
            />
            <div className="registrytools">
              <label>
                User role
                <select
                  value={roleFilter}
                  onChange={(e) => {
                    setUserPage(0);
                    setRoleFilter(e.target.value as 'all' | 'admin' | 'user');
                  }}
                >
                  <option value="all">All roles</option>
                  <option value="admin">Administrators</option>
                  <option value="user">Users</option>
                </select>
              </label>
              <label>
                User status
                <select
                  value={userStatusFilter}
                  onChange={(e) => {
                    setUserPage(0);
                    setUserStatusFilter(e.target.value as 'all' | 'active' | 'suspended');
                  }}
                >
                  <option value="all">All statuses</option>
                  <option value="active">Active</option>
                  <option value="suspended">Suspended</option>
                </select>
              </label>
              <label>
                Domain status
                <select
                  value={domainStatusFilter}
                  onChange={(e) => {
                    setDomainPage(0);
                    setDomainStatusFilter(e.target.value as 'all' | 'active' | 'suspended');
                  }}
                >
                  <option value="all">All domains</option>
                  <option value="active">Active</option>
                  <option value="suspended">Suspended</option>
                </select>
              </label>
            </div>
            <div className="domainactions">
              <button disabled={loading}>Search</button>
              <button
                type="button"
                className="themebutton"
                onClick={() => {
                  setSearch('');
                  setQueryText('');
                  setRoleFilter('all');
                  setUserStatusFilter('all');
                  setDomainStatusFilter('all');
                  setUserPage(0);
                  setDomainPage(0);
                }}
              >
                Clear filters
              </button>
            </div>
          </form>

          <div className="accountbar" id="admin-users">
            <h3>Registered users</h3>
            <button disabled={exporting} onClick={() => void exportCsv('users')}>
              Export all users CSV
            </button>
          </div>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Registered</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.slice(0, 25).map((u) => (
                  <tr key={u.id}>
                    <td>{u.id}</td>
                    <td>{u.email}</td>
                    <td>{u.is_admin ? 'Administrator' : 'User'}</td>
                    <td><span className={u.is_active?"domain-status is-active":"domain-status"}>{u.is_active ? 'Active' : 'Suspended'}</span></td>
                    <td>{u.created_at ? new Date(u.created_at).toLocaleString() : 'Unknown (legacy)'}</td>
                    <td>
                      <div className="domainactions">
                        <button type="button" onClick={() => void inspectUser(u.id)}>
                          Details
                        </button>
                        <button
                          type="button"
                          className={u.is_active ? 'danger' : ''}
                          onClick={() => {
                            setModerationNote('');
                            setUserActionTarget(u);
                          }}
                        >
                          {u.is_active ? 'Suspend' : 'Activate'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {users.length === 0 && <p>No users on this page.</p>}
          {pagination(userPage, setUserPage, users.length)}

          {selectedUser && (
            <div className="accountpanel">
              <div className="accountbar">
                <h4>
                  User #{selectedUser.id} · {selectedUser.email}
                </h4>
                <button type="button" className="themebutton" onClick={() => setSelectedUser(null)}>
                  Close
                </button>
              </div>
              <p className="muted">
                Display name: {selectedUser.display_name || '—'} · Verified: {selectedUser.email_verified ? 'Yes' : 'No'} · Active sessions: {selectedUser.active_sessions}
              </p>
              <p>Owned domains ({selectedUser.domains.length}): {selectedUser.domains.map((d) => d.name).join(', ') || 'None'}</p>
            </div>
          )}

          <div className="accountbar" id="admin-domains">
            <h3>Domain registry</h3>
            <button disabled={exporting} onClick={() => void exportCsv('domains')}>
              Export all domains CSV
            </button>
          </div>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Owner</th>
                  <th>Reserved at</th>
                  <th>Moderation</th>
                  <th>DNS</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {domains.slice(0, 25).map((d) => (
                  <tr key={d.id}>
                    <td>{d.name}</td>
                    <td>
                      #{d.owner_id} · {d.owner_email}
                    </td>
                    <td>{new Date(d.created_at).toLocaleString()}</td>
                    <td>{d.suspended ? `Suspended (${d.suspended_reason || 'policy'})` : 'Active'}</td>
                    <td><span className={d.dns_active?"domain-status is-active":"domain-status"}>{d.dns_active ? 'Active' : 'Inactive'}</span></td>
                    <td>
                      <button
                        type="button"
                        className={d.suspended ? '' : 'danger'}
                        onClick={() => {
                          setModerationNote('');
                          setDomainActionTarget(d);
                        }}
                      >
                        {d.suspended ? 'Unsuspend' : 'Suspend'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {domains.length === 0 && <p>No domains on this page.</p>}
          {pagination(domainPage, setDomainPage, domains.length)}
        </>
      )}

      <div id="admin-moderation" className="management">
        <Moderation token={token} />
      </div>

      {userActionTarget && (
        <div className="modal-backdrop" role="presentation" onClick={() => !actionBusy && setUserActionTarget(null)}>
          <div className="modal-card" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <h3>{userActionTarget.is_active ? 'Suspend user account' : 'Activate user account'}</h3>
            <p className="muted">
              Target: {userActionTarget.email}. This action is recorded in the audit log.
            </p>
            <label htmlFor="user-mod-note">Audit note</label>
            <input
              id="user-mod-note"
              value={moderationNote}
              onChange={(e) => setModerationNote(e.target.value)}
              placeholder="Reason for status change (min 3 characters)"
            />
            <div className="domainactions">
              <button type="button" className="themebutton" disabled={actionBusy} onClick={() => setUserActionTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                className={userActionTarget.is_active ? 'danger' : ''}
                disabled={actionBusy}
                onClick={() => void confirmUserStatus()}
              >
                {actionBusy ? 'Working…' : userActionTarget.is_active ? 'Confirm suspend' : 'Confirm activate'}
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={domainActionTarget !== null}
        title={domainActionTarget?.suspended ? 'Restore domain' : 'Suspend domain'}
        message={
          domainActionTarget
            ? `${domainActionTarget.suspended ? 'Unsuspend' : 'Suspend'} domain ${domainActionTarget.name}? Suspended domains block DNS changes.`
            : ''
        }
        confirmLabel={domainActionTarget?.suspended ? 'Confirm restore' : 'Confirm suspend'}
        danger={!domainActionTarget?.suspended}
        busy={actionBusy}
        onConfirm={() => void confirmDomainModeration()}
        onCancel={() => setDomainActionTarget(null)}
      />
    </section>
  );
}
