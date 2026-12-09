import { useEffect, useState } from 'react';
import { errorText, request } from './managementApi';

type Summary = {
  reservations: number;
  quota: number;
  remaining: number;
  configured_domains: number;
  pending_changes: number;
  pending_deletions: number;
  record_types: Record<string, number>;
  recent_reservations: { name: string; created_at: string }[];
  activity_count_30d?: number;
  unread_notifications?: number;
  active_api_keys?: number;
  total_api_usage?: number;
};

export default function WorkspaceAnalytics({ token, domainCount }: { token: string; domainCount: number }) {
  const [data, setData] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [chartMode, setChartMode] = useState<'count'|'share'>('count');

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setData(null);
    setError('');
    request<Summary>(token, '/tools/workspace-summary', 'GET', undefined, c.signal)
      .then((r) => {
        if (!c.signal.aborted) setData(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [token, domainCount, revision]);

  const total = data ? Object.values(data.record_types).reduce((a, b) => a + b, 0) : 0;

  return (
    <section className="management" id="analytics">
      <div className="accountbar">
        <div>
          <span className="sectiontag">WORKSPACE METRICS</span>
          <h3>Workspace analytics</h3>
        </div>
        <button disabled={loading} onClick={() => setRevision((v) => v + 1)}>
          Refresh analytics
        </button>
      </div>
      {loading && <p role="status">Loading analytics…</p>}
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <div className="metrics">
            {[
              ['Configured domains', data.configured_domains],
              ['Pending changes', data.pending_changes],
              ['Remaining quota', data.remaining],
              ['30-day activity events', data.activity_count_30d ?? 0],
              ['Active API keys', data.active_api_keys ?? 0],
              ['API key requests', data.total_api_usage ?? 0],
            ].map(([name, n]) => (
              <article key={String(name)}>
                <span className="muted">{name}</span>
                <h3>{n}</h3>
              </article>
            ))}
          </div>
          <div className="analytics-visuals">
            <article className="analytics-chart">
              <div className="chart-heading"><div><span className="sectiontag">CAPACITY</span><h4>Reservation usage</h4></div><span className="badge">Current snapshot</span></div>
              <div className="quota-display"><svg viewBox="0 0 120 120" role="img" aria-label={`${data.reservations} of ${data.quota} reservations used`}><circle cx="60" cy="60" r="48" className="quota-track"/><circle cx="60" cy="60" r="48" className="quota-fill" pathLength="100" strokeDasharray={`${Math.min(100,100*data.reservations/Math.max(1,data.quota))} 100`} transform="rotate(-90 60 60)"/><text x="60" y="58" textAnchor="middle" className="quota-number">{data.reservations}/{data.quota}</text><text x="60" y="74" textAnchor="middle" className="quota-label">USED</text></svg><div><strong>{data.remaining} remaining</strong><p className="muted">Based on your current reservation allowance.</p></div></div>
            </article>
            <article className="analytics-chart"><div className="chart-heading"><div><span className="sectiontag">DNS INVENTORY</span><h4>Record mix</h4></div><div className="chart-toggle" aria-label="Chart display"><button type="button" aria-pressed={chartMode==='count'} onClick={()=>setChartMode('count')}>Count</button><button type="button" aria-pressed={chartMode==='share'} onClick={()=>setChartMode('share')}>Share</button></div></div>
              {total===0?<div className="chart-empty"><span>∅</span><strong>No saved records yet</strong><small>Configure DNS to populate this chart.</small></div>:<div className="record-bars">{Object.entries(data.record_types).sort(([a],[b])=>a.localeCompare(b)).map(([kind,n])=><div className="record-bar" key={kind}><span>{kind}</span><meter min={0} max={Math.max(total,1)} value={n} aria-label={kind+' record share'}/><strong>{chartMode==='count'?n:Math.round(100*n/total)+'%'}</strong></div>)}</div>}
            </article>
          </div>
          <h4>Saved record distribution</h4>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Type</th>
                  <th>Count</th>
                  <th>Share</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.record_types).map(([kind, n]) => (
                  <tr key={kind}>
                    <td>{kind}</td>
                    <td>{n}</td>
                    <td>
                      <meter min={0} max={Math.max(total, 1)} value={n} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h4>Recent reservations</h4>
          {data.recent_reservations.length ? (
            <ul>
              {data.recent_reservations.map((r) => (
                <li key={r.name}>
                  {r.name} · {new Date(r.created_at).toLocaleString()}
                </li>
              ))}
            </ul>
          ) : (
            <p>No current reservations.</p>
          )}
          <p className="muted">
            Current owned records and recorded account events only; not historical web traffic or public DNS verification.
          </p>
          <section className="accountpanel">
            <h4>Workspace snapshot alerts</h4>
            {data.pending_changes > 0 ? (
              <p role="status">
                {data.pending_changes} DNS changes await operator synchronization, including {data.pending_deletions} deletion requests.
              </p>
            ) : (
              <p>No pending DNS changes in this snapshot.</p>
            )}
            {data.remaining === 0 && <p>Reservation quota reached.</p>}
          </section>
        </>
      )}
    </section>
  );
}
