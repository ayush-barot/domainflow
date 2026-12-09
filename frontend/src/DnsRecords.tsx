import { useEffect, useState, type FormEvent } from 'react';
import ConfirmDialog from './ConfirmDialog';
import { errorText, request } from './managementApi';

const RECORD_TYPES = ['A', 'AAAA', 'CNAME', 'TXT', 'MX', 'CAA', 'SRV'] as const;

const HINTS: Record<string, string> = {
  A: 'Public IPv4 address, e.g. 93.184.216.34',
  AAAA: 'Public IPv6 address, e.g. 2606:2800:220:1:248:1893:25c8:1946',
  CNAME: 'Target hostname (cannot coexist with other records), e.g. app.example.org',
  TXT: 'Printable ASCII text, e.g. v=spf1 -all',
  MX: 'Priority and target hostname, e.g. 10 mail.example.org',
  CAA: 'Flags tag value, e.g. 0 issue letsencrypt.org',
  SRV: 'Priority weight port target, e.g. 10 5 443 svc.example.org',
};

type DomainDetails = {
  id: number;
  name: string;
  status: string;
  dns_active: boolean;
  created_at?: string | null;
  record_count?: number;
  pending_changes?: number;
  sync_errors?: number;
};

type RecordRow = {
  id: number;
  type: string;
  value: string;
  ttl: number;
  status: string;
  deleted: boolean;
  sync_error?: string | null;
  last_synced_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

type HistoryRow = {
  id: number;
  action: string;
  type: string;
  value: string;
  ttl: number;
  detail?: string | null;
  created_at: string;
};

type Preview = {
  rrset: { name: string; type: string; ttl: number; records: { content: string }[] };
  applied: boolean;
};

export default function DnsRecords({ token, domainId }: { token: string; domainId: number }) {
  const path = '/domains/' + domainId + '/dns/records';
  const [details, setDetails] = useState<DomainDetails | null>(null);
  const [rows, setRows] = useState<RecordRow[]>([]);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [filter, setFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');

  const [editingId, setEditingId] = useState<number | null>(null);
  const [kind, setKind] = useState('A');
  const [value, setValue] = useState('');
  const [ttl, setTtl] = useState(300);
  const [preview, setPreview] = useState<Preview | null>(null);

  const [confirmRow, setConfirmRow] = useState<RecordRow | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    Promise.all([
      request<DomainDetails>(token, '/domains/' + domainId, 'GET', undefined, c.signal),
      request<RecordRow[]>(token, path, 'GET', undefined, c.signal),
      request<HistoryRow[]>(token, '/domains/' + domainId + '/dns/history?limit=15', 'GET', undefined, c.signal),
    ])
      .then(([d, r, h]) => {
        if (c.signal.aborted) return;
        setDetails(d);
        setRows(r);
        setHistory(h);
      })
      .catch((e) => {
        if (!c.signal.aborted) setMessage(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [token, domainId, path, revision]);

  const visible = rows.filter(
    (r) =>
      (typeFilter === 'all' || r.type === typeFilter) &&
      [r.type, r.value, String(r.ttl), r.sync_error || ''].some((v) =>
        v.toLowerCase().includes(filter.toLowerCase()),
      ),
  );

  async function runPreview() {
    setBusy(true);
    setMessage('');
    setPreview(null);
    try {
      const res = await request<Preview>(token, '/domains/' + domainId + '/dns/preview', 'POST', {
        type: kind,
        value,
        ttl,
      });
      setPreview(res);
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      await request(token, '/domains/' + domainId + '/dns/preview', 'POST', { type: kind, value, ttl });
      if (editingId !== null) {
        await request(token, path + '/' + editingId, 'PATCH', { value, ttl });
        setMessage('Record updated. Publication requires operator synchronization.');
      } else {
        await request(token, path, 'PUT', { type: kind, value, ttl });
        setMessage('Desired record saved. Publication requires operator synchronization.');
      }
      setEditingId(null);
      setValue('');
      setPreview(null);
      setRevision((v) => v + 1);
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function confirmDelete() {
    if (!confirmRow) return;
    setBusy(true);
    setMessage('');
    try {
      await request(token, path + '/' + confirmRow.id, 'DELETE');
      setRows((old) => old.map((r) => (r.id === confirmRow.id ? { ...r, deleted: true, status: 'pending' } : r)));
      setMessage('Deletion request saved. No further action is needed until DNS synchronization is enabled.');
      setConfirmRow(null);
      setRevision((v) => v + 1);
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function retrySync(row: RecordRow) {
    setBusy(true);
    setMessage('');
    try {
      await request(token, path + '/' + row.id + '/retry', 'POST');
      setMessage('Record queued for operator synchronization retry.');
      setRevision((v) => v + 1);
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="management" id="dns-manager">
      {details && (
        <div className="accountpanel">
          <div className="accountbar">
            <div>
              <span className="sectiontag">DOMAIN DETAILS</span>
              <h3>{details.name}</h3>
              <p className="muted">
                Reserved {details.created_at ? new Date(details.created_at).toLocaleString() : 'Unknown'} ·{' '}
                {details.dns_active ? 'Public DNS active' : 'Internal reservation · public DNS inactive'}
              </p>
            </div>
            <span className="badge">{details.status}</span>
          </div>
          <div className="metrics">
            <article>
              <span className="muted">Active records</span>
              <h3>{details.record_count ?? rows.filter((r) => !r.deleted).length}</h3>
            </article>
            <article>
              <span className="muted">Pending sync</span>
              <h3>{details.pending_changes ?? rows.filter((r) => r.status === 'pending').length}</h3>
            </article>
            <article>
              <span className="muted">Sync errors</span>
              <h3>{details.sync_errors ?? rows.filter((r) => Boolean(r.sync_error)).length}</h3>
            </article>
          </div>
        </div>
      )}

      <div className="accountbar">
        <div>
          <h3>Saved DNS records</h3>
          <p className="muted">
            Supports multiple values for A, AAAA, TXT, MX, CAA, and SRV. CNAME cannot coexist with other record types. Public DNS is not connected yet.
          </p>
        </div>
        <button type="button" disabled={busy || loading} onClick={() => setRevision((v) => v + 1)}>
          Refresh records
        </button>
      </div>

      <div className="registrytools">
        <label>
          Search records
          <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Type, value, TTL or error" />
        </label>
        <label>
          Record type
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">All types</option>
            {RECORD_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading ? (
        <p role="status">Loading records…</p>
      ) : (
        <div className="tablewrap recordgrid">
          <table>
            <thead>
              <tr>
                <th>Type</th>
                <th>Value</th>
                <th>TTL (s)</th>
                <th>Sync status</th>
                <th>Updated</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.length === 0 ? (
                <tr>
                  <td colSpan={6}>{rows.length ? 'No matching records.' : 'No saved records.'}</td>
                </tr>
              ) : (
                visible.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <strong>{r.type}</strong>
                    </td>
                    <td className="recordvalue">
                      {r.value}
                      {r.sync_error && <div className="error">Error: {r.sync_error}</div>}
                    </td>
                    <td>{r.ttl}</td>
                    <td>
                      {r.deleted
                        ? 'Deletion pending · request saved'
                        : r.sync_error
                          ? 'Sync failed · retryable'
                          : r.status === 'pending'
                            ? 'Pending sync'
                            : 'Accepted by DNS server'}
                    </td>
                    <td>{r.updated_at ? new Date(r.updated_at).toLocaleString() : '—'}</td>
                    <td>
                      <div className="domainactions">
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await navigator.clipboard.writeText(r.value);
                              setMessage('Record value copied.');
                            } catch {
                              setMessage('Clipboard unavailable. Select and copy the value manually.');
                            }
                          }}
                        >
                          Copy
                        </button>
                        <button
                          type="button"
                          disabled={busy || loading}
                          onClick={() => {
                            setEditingId(r.id);
                            setKind(r.type);
                            setValue(r.value);
                            setTtl(r.ttl);
                            setPreview(null);
                          }}
                        >
                          Edit / restore
                        </button>
                        {r.sync_error && (
                          <button type="button" disabled={busy || loading} onClick={() => void retrySync(r)}>
                            Retry sync
                          </button>
                        )}
                        <button
                          type="button"
                          className="danger"
                          disabled={busy || loading || r.deleted}
                          onClick={() => setConfirmRow(r)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <form className="accountpanel" onSubmit={save}>
        <div className="accountbar">
          <h3>{editingId !== null ? `Edit ${kind} record #${editingId}` : 'Unified DNS record editor'}</h3>
          {editingId !== null && (
            <button
              type="button"
              className="themebutton"
              onClick={() => {
                setEditingId(null);
                setValue('');
                setPreview(null);
              }}
            >
              Cancel edit
            </button>
          )}
        </div>
        <label htmlFor="save-kind">Type</label>
        <select
          id="save-kind"
          disabled={editingId !== null}
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setPreview(null);
          }}
        >
          {RECORD_TYPES.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </select>
        <label htmlFor="save-value">Value</label>
        <input
          id="save-value"
          required
          maxLength={253}
          placeholder={HINTS[kind]}
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            setPreview(null);
          }}
        />
        <p className="muted">{HINTS[kind]}</p>
        <label htmlFor="save-ttl">TTL (seconds)</label>
        <input
          id="save-ttl"
          type="number"
          min={60}
          max={86400}
          required
          value={ttl}
          onChange={(e) => {
            setTtl(Number(e.target.value));
            setPreview(null);
          }}
        />
        <div className="domainactions">
          {[60, 300, 600, 3600, 86400].map((v) => (
            <button type="button" key={v} aria-pressed={ttl === v} onClick={() => setTtl(v)}>
              {v}s
            </button>
          ))}
        </div>
        <p className="muted">Records are validated before saving. Saving does not publish DNS.</p>
        <div className="domainactions">
          <button type="button" className="themebutton" disabled={busy || loading || !value.trim()} onClick={() => void runPreview()}>
            Validate record
          </button>
          <button disabled={busy || loading}>{editingId !== null ? 'Update record' : 'Save desired record'}</button>
        </div>
        {preview && (
          <div role="status" className="previewresult">
            <strong>Preview only — not published</strong>
            <p>
              {preview.rrset.name} · {preview.rrset.type} · TTL {preview.rrset.ttl}
            </p>
            <p>{preview.rrset.records.map((r) => r.content).join(', ')}</p>
          </div>
        )}
      </form>

      <h4>DNS configuration history</h4>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Action</th>
              <th>Type</th>
              <th>Value</th>
              <th>TTL</th>
            </tr>
          </thead>
          <tbody>
            {history.length === 0 ? (
              <tr>
                <td colSpan={5}>No DNS configuration changes recorded yet.</td>
              </tr>
            ) : (
              history.map((h) => (
                <tr key={h.id}>
                  <td>{new Date(h.created_at).toLocaleString()}</td>
                  <td>{h.action}</td>
                  <td>{h.type}</td>
                  <td className="recordvalue">{h.value}</td>
                  <td>{h.ttl}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {message && (
        <p role="status" className="feedback">
          {message}
        </p>
      )}

      <ConfirmDialog
        open={confirmRow !== null}
        title="Confirm DNS record deletion"
        message={
          confirmRow
            ? `Queue deletion of ${confirmRow.type} record (${confirmRow.value})?`
            : ''
        }
        confirmLabel="Confirm delete"
        danger
        busy={busy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setConfirmRow(null)}
      />
    </section>
  );
}
