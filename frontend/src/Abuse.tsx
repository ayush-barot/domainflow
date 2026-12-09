import { useEffect, useState, type FormEvent } from 'react';
import { errorText, request } from './managementApi';

type Report = { id: number; name: string; reason: string; status: string; created_at?: string | null };
type Audit = {
  id: number;
  actor_id: number;
  actor_email?: string;
  action: string;
  target: string;
  note: string;
  created_at: string;
};

export function ReportAbuse({ token }: { token: string }) {
  const [name, setName] = useState('');
  const [reason, setReason] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      const r = await request<{ id: number }>(token, '/abuse/reports', 'POST', { name, reason });
      setMessage('Report #' + r.id + ' submitted for review.');
      setName('');
      setReason('');
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="accountpanel" onSubmit={submit}>
      <h3>Report abuse</h3>
      <p className="muted">Report a reserved name. Do not include passwords or other sensitive information.</p>
      <label htmlFor="report-name">Domain label</label>
      <input id="report-name" required maxLength={63} value={name} onChange={(e) => setName(e.target.value)} />
      <label htmlFor="report-reason">Reason</label>
      <textarea
        id="report-reason"
        required
        minLength={10}
        maxLength={1000}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      <button disabled={busy}>Submit report</button>
      <p role="status">{message}</p>
    </form>
  );
}

export function Moderation({ token }: { token: string }) {
  const [reports, setReports] = useState<Report[]>([]);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [reportPage, setReportPage] = useState(0);
  const [auditPage, setAuditPage] = useState(0);
  const [reportStatusFilter, setReportStatusFilter] = useState<'all' | 'open' | 'reviewed' | 'dismissed'>('all');
  const [auditActionFilter, setAuditActionFilter] = useState('');

  const [revision, setRevision] = useState(0);
  const [loadingReports, setLoadingReports] = useState(true);
  const [loadingAudit, setLoadingAudit] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [selected, setSelected] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [status, setStatus] = useState<'reviewed' | 'dismissed'>('reviewed');

  useEffect(() => {
    const c = new AbortController();
    setLoadingReports(true);
    const q = '?offset=' + reportPage * 25 + '&limit=26&status=' + reportStatusFilter;
    request<Report[]>(token, '/admin/reports' + q, 'GET', undefined, c.signal)
      .then((r) => {
        if (!c.signal.aborted) setReports(r);
      })
      .catch((e) => {
        if (!c.signal.aborted) setMessage(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoadingReports(false);
      });
    return () => c.abort();
  }, [token, reportPage, reportStatusFilter, revision]);

  useEffect(() => {
    const c = new AbortController();
    setLoadingAudit(true);
    const q = '?offset=' + auditPage * 25 + '&limit=26&action=' + encodeURIComponent(auditActionFilter);
    request<Audit[]>(token, '/admin/audit' + q, 'GET', undefined, c.signal)
      .then((a) => {
        if (!c.signal.aborted) setAudit(a);
      })
      .catch((e) => {
        if (!c.signal.aborted) setMessage(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoadingAudit(false);
      });
    return () => c.abort();
  }, [token, auditPage, auditActionFilter, revision]);

  async function review(e: FormEvent) {
    e.preventDefault();
    if (selected === null) return;
    setBusy(true);
    setMessage('');
    try {
      await request(token, '/admin/reports/' + selected, 'PATCH', { status, note });
      setSelected(null);
      setNote('');
      setMessage('Review recorded. DNS has not been changed.');
      setRevision((v) => v + 1);
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="management">
      <div className="accountbar">
        <div>
          <h3>Abuse moderation</h3>
          <p className="muted">Review or dismiss reports; domain suspension is controlled separately in the domain registry.</p>
        </div>
        <button disabled={busy || loadingReports || loadingAudit} onClick={() => setRevision((v) => v + 1)}>
          Refresh moderation
        </button>
      </div>

      <div className="registrytools">
        <label>
          Report status
          <select
            value={reportStatusFilter}
            onChange={(e) => {
              setReportPage(0);
              setReportStatusFilter(e.target.value as 'all' | 'open' | 'reviewed' | 'dismissed');
            }}
          >
            <option value="all">All reports</option>
            <option value="open">Open</option>
            <option value="reviewed">Reviewed</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </label>
      </div>

      {loadingReports ? (
        <p>Loading reports…</p>
      ) : (
        <>
          {reports.length === 0 && <p>No reports on this page.</p>}
          {reports.slice(0, 25).map((r) => (
            <article className="reportcard" key={r.id}>
              <strong>
                #{r.id} · {r.name} · {r.status}
              </strong>
              <p className="recordvalue">{r.reason}</p>
              {r.status === 'open' && (
                <button
                  disabled={busy}
                  onClick={() => {
                    setSelected(r.id);
                    setNote('');
                  }}
                >
                  Review report
                </button>
              )}
            </article>
          ))}
          <div className="domainactions">
            <button
              disabled={busy || reportPage === 0}
              onClick={() => {
                setSelected(null);
                setReportPage((p) => p - 1);
              }}
            >
              Previous reports
            </button>
            <span>Reports page {reportPage + 1}</span>
            <button
              disabled={busy || reports.length <= 25}
              onClick={() => {
                setSelected(null);
                setReportPage((p) => p + 1);
              }}
            >
              Next reports
            </button>
          </div>
        </>
      )}

      {selected !== null && (
        <form className="accountpanel" onSubmit={review}>
          <h4>Review #{selected}</h4>
          <label htmlFor="review-status">Decision</label>
          <select
            id="review-status"
            value={status}
            onChange={(e) => setStatus(e.target.value === 'dismissed' ? 'dismissed' : 'reviewed')}
          >
            <option value="reviewed">Reviewed</option>
            <option value="dismissed">Dismissed</option>
          </select>
          <label htmlFor="review-note">Audit note</label>
          <textarea
            id="review-note"
            required
            minLength={3}
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <button disabled={busy}>Record decision</button>
          <button type="button" disabled={busy} onClick={() => setSelected(null)}>
            Cancel
          </button>
        </form>
      )}

      <h3>Moderation &amp; admin audit log</h3>
      <div className="registrytools">
        <label>
          Filter by action
          <input
            value={auditActionFilter}
            onChange={(e) => {
              setAuditPage(0);
              setAuditActionFilter(e.target.value);
            }}
            placeholder="e.g. report., user., domain."
          />
        </label>
      </div>
      {loadingAudit ? (
        <p>Loading audit log…</p>
      ) : (
        <>
          {audit.length === 0 && <p>No audit events on this page.</p>}
          {audit.slice(0, 25).map((a) => (
            <article className="reportcard" key={a.id}>
              <strong>
                {a.action} · target #{a.target}
              </strong>
              <p className="recordvalue">{a.note}</p>
              <p className="muted">
                Actor #{a.actor_id}
                {a.actor_email ? ` (${a.actor_email})` : ''} · {new Date(a.created_at).toLocaleString()}
              </p>
            </article>
          ))}
          <div className="domainactions">
            <button disabled={busy || auditPage === 0} onClick={() => setAuditPage((p) => p - 1)}>
              Previous audit
            </button>
            <span>Audit page {auditPage + 1}</span>
            <button disabled={busy || audit.length <= 25} onClick={() => setAuditPage((p) => p + 1)}>
              Next audit
            </button>
          </div>
        </>
      )}
      <p role="status">{message}</p>
    </section>
  );
}
