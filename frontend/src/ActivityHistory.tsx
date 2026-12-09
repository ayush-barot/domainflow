import { useEffect, useState } from 'react';
import { errorText, request } from './managementApi';

type ActivityItem = {
  id: number;
  category: string;
  action: string;
  target: string;
  detail: string;
  created_at: string;
};

export default function ActivityHistory({ token, refreshKey }: { token: string; refreshKey: number }) {
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [category, setCategory] = useState<'all' | 'domain' | 'dns' | 'security' | 'api'>('all');
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError('');
    const q = `?offset=${page * 10}&limit=11&category=${category}`;
    request<ActivityItem[]>(token, '/activity' + q, 'GET', undefined, c.signal)
      .then((res) => {
        if (!c.signal.aborted) setItems(res);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [token, category, page, refreshKey]);

  return (
    <section className="management" id="activity">
      <div className="accountbar">
        <div>
          <span className="sectiontag">ACTIVITY LOG</span>
          <h3>Workspace activity history</h3>
        </div>
        <label>
          Category{' '}
          <select
            value={category}
            onChange={(e) => {
              setPage(0);
              setCategory(e.target.value as 'all' | 'domain' | 'dns' | 'security' | 'api');
            }}
          >
            <option value="all">All events</option>
            <option value="domain">Domains</option>
            <option value="dns">DNS</option>
            <option value="security">Security</option>
            <option value="api">Developer API</option>
          </select>
        </label>
      </div>

      {loading && <p role="status">Loading activity…</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Category</th>
              <th>Action</th>
              <th>Target</th>
              <th>Detail</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td colSpan={5}>No recorded activity in this category.</td>
              </tr>
            ) : (
              items.slice(0, 10).map((a) => (
                <tr key={a.id}>
                  <td>{new Date(a.created_at).toLocaleString()}</td>
                  <td>{a.category}</td>
                  <td>{a.action}</td>
                  <td>{a.target}</td>
                  <td className="recordvalue">{a.detail}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="domainactions">
        <button type="button" disabled={loading || page === 0} onClick={() => setPage((p) => p - 1)}>
          Previous
        </button>
        <span>Page {page + 1}</span>
        <button type="button" disabled={loading || items.length <= 10} onClick={() => setPage((p) => p + 1)}>
          Next
        </button>
      </div>
    </section>
  );
}
