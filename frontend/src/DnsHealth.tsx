import { useState } from 'react';
import { errorText, request } from './managementApi';

type HealthCheck = {
  id?: number;
  type: string;
  value?: string;
  valid: boolean;
  status: string;
  sync_error?: string | null;
};

type Health = {
  name: string;
  scope: string;
  public_resolution: string;
  tls: string;
  connectivity: string;
  conflict: boolean;
  checks: HealthCheck[];
  recommendations: string[];
};

export default function DnsHealth({ token, domainId }: { token: string; domainId: number }) {
  const [result, setResult] = useState<Health | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function check() {
    setBusy(true);
    setError('');
    setResult(null);
    try {
      setResult(await request<Health>(token, '/tools/dns-health/' + domainId));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="management" id="dns-health">
      <h3>DNS configuration health</h3>
      <p className="muted">Inspect saved records only. This does not establish public DNS resolution, HTTPS or connectivity.</p>
      <button disabled={busy} onClick={() => void check()}>
        {busy ? 'Checking…' : 'Check configuration'}
      </button>
      {error && <p role="alert" className="error">{error}</p>}
      {result && (
        <>
          <p>
            Reservation: {result.name} · {result.conflict ? 'CNAME conflict detected' : 'No CNAME conflict detected'}
          </p>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Record</th>
                  <th>Value</th>
                  <th>Validation</th>
                  <th>Sync state</th>
                </tr>
              </thead>
              <tbody>
                {result.checks.length ? (
                  result.checks.map((r, i) => (
                    <tr key={r.id ?? `${r.type}-${i}`}>
                      <td>{r.type}</td>
                      <td className="recordvalue">{r.value || '—'}</td>
                      <td>{r.valid ? 'Valid' : 'Invalid'}</td>
                      <td>{r.status.replaceAll('_', ' ')}</td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={4}>No saved records.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <h4>Recommendations</h4>
          {result.recommendations.length ? (
            <ul>
              {result.recommendations.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
          ) : (
            <p>No stored configuration issues detected.</p>
          )}
          <p className="muted">Public DNS, TLS and connectivity: not checked.</p>
        </>
      )}
    </section>
  );
}
