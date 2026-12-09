import { useEffect, useState } from 'react';
import { errorText, request } from './managementApi';

type NotificationItem = {
  id: number;
  kind: string;
  title: string;
  message: string;
  read: boolean;
  read_at: string | null;
  created_at: string;
};

type NotificationResponse = {
  unread_count: number;
  items: NotificationItem[];
};

export default function NotificationsCenter({ token, refreshKey }: { token: string; refreshKey: number }) {
  const [data, setData] = useState<NotificationResponse | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError('');
    const q = `?offset=${page * 10}&limit=11&unread_only=${unreadOnly}`;
    request<NotificationResponse>(token, '/notifications' + q, 'GET', undefined, c.signal)
      .then((res) => {
        if (!c.signal.aborted) setData(res);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [token, page, unreadOnly, refreshKey, revision]);

  async function markRead(id: number) {
    setBusy(true);
    try {
      await request(token, `/notifications/${id}/read`, 'POST');
      setRevision((v) => v + 1);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function markAllRead() {
    setBusy(true);
    try {
      await request(token, '/notifications/read-all', 'POST');
      setRevision((v) => v + 1);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const items = data?.items ?? [];

  return (
    <section className="management" id="notifications">
      <div className="accountbar">
        <div>
          <span className="sectiontag">NOTIFICATION INBOX</span>
          <h3>
            Notifications {data ? `(${data.unread_count} unread)` : ''}
          </h3>
        </div>
        <div className="domainactions">
          <button
            type="button"
            className="themebutton"
            onClick={() => {
              setPage(0);
              setUnreadOnly((v) => !v);
            }}
          >
            {unreadOnly ? 'Show all' : 'Unread only'}
          </button>
          <button type="button" disabled={busy || !data?.unread_count} onClick={() => void markAllRead()}>
            Mark all read
          </button>
        </div>
      </div>

      {loading && <p role="status">Loading notifications…</p>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}

      {!loading && items.length === 0 ? (
        <p className="muted">No notifications in this view.</p>
      ) : (
        items.slice(0, 10).map((item) => (
          <article className="reportcard" key={item.id}>
            <div className="accountbar">
              <div>
                <strong>
                  [{item.kind}] {item.title}
                </strong>{' '}
                <span className="badge">{item.read ? 'Read' : 'Unread'}</span>
                <p>{item.message}</p>
                <p className="muted">{new Date(item.created_at).toLocaleString()}</p>
              </div>
              {!item.read && (
                <button type="button" disabled={busy} onClick={() => void markRead(item.id)}>
                  Mark read
                </button>
              )}
            </div>
          </article>
        ))
      )}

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
