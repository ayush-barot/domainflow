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
