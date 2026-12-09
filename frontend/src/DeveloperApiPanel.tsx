import { useEffect, useState, type FormEvent } from 'react';
import ConfirmDialog from './ConfirmDialog';
import { errorText, request } from './managementApi';

const ALL_SCOPES = ['domains:read', 'domains:write', 'dns:read', 'dns:write', 'tools:read'] as const;

type ApiKeyItem = {
  id: number;
  name: string;
  key_prefix: string;
  scopes: string[];
  expires_at: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  usage_count: number;
  created_at: string;
  active: boolean;
};

type CreatedKeyResponse = ApiKeyItem & { api_key: string };

export default function DeveloperApiPanel({ token, onChanged }: { token: string; onChanged?: () => void }) {
  const [keys, setKeys] = useState<ApiKeyItem[]>([]);
  const [name, setName] = useState('');
  const [scopes, setScopes] = useState<string[]>(['domains:read', 'dns:read', 'tools:read']);
  const [expiresDays, setExpiresDays] = useState(90);
  const [createdSecret, setCreatedSecret] = useState('');
  const [revokeTarget, setRevokeTarget] = useState<ApiKeyItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    request<ApiKeyItem[]>(token, '/developer/keys', 'GET', undefined, c.signal)
      .then((rows) => {
        if (!c.signal.aborted) setKeys(rows);
      })
      .catch((e) => {
        if (!c.signal.aborted) setMessage(errorText(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [token, revision]);

  function toggleScope(scope: string) {
    setScopes((old) => (old.includes(scope) ? old.filter((s) => s !== scope) : [...old, scope]));
  }

  async function createKey(e: FormEvent) {
    e.preventDefault();
    if (!scopes.length) {
      setMessage('Select at least one explicit scope.');
      return;
    }
    setBusy(true);
    setMessage('');
    setCreatedSecret('');
    try {
      const created = await request<CreatedKeyResponse>(token, '/developer/keys', 'POST', {
        name,
        scopes,
        expires_in_days: expiresDays,
      });
      setCreatedSecret(created.api_key);
      setName('');
      setRevision((v) => v + 1);
      onChanged?.();
      setMessage('API key created. Copy it now; it will not be displayed again.');
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirmRevoke() {
    if (!revokeTarget) return;
    setBusy(true);
    setMessage('');
    try {
      await request(token, `/developer/keys/${revokeTarget.id}`, 'DELETE');
      setRevokeTarget(null);
      setRevision((v) => v + 1);
      onChanged?.();
      setMessage('API key revoked.');
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="management" id="developer-api">
      <span className="sectiontag">DEVELOPER API &amp; CLI</span>
      <h3>API keys</h3>
      <p className="muted">
        Generate scoped keys for the <code>/api/v1/dev/*</code> endpoints and <code>cli/nexora_cli.py</code>. Keys store only a cryptographic digest and never grant administrator, billing, or password access.
      </p>

      <form className="accountpanel" onSubmit={createKey}>
        <label htmlFor="api-key-name">Key label</label>
        <input
          id="api-key-name"
          required
          minLength={2}
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="CI deploy script"
        />
        <label htmlFor="api-key-expiry">Expires in (days)</label>
        <input
          id="api-key-expiry"
          type="number"
          min={1}
          max={365}
          required
          value={expiresDays}
          onChange={(e) => setExpiresDays(Number(e.target.value))}
        />
        <div className="registrytools">
          {ALL_SCOPES.map((s) => (
            <label className="checklabel" key={s}>
              <input type="checkbox" checked={scopes.includes(s)} onChange={() => toggleScope(s)} />
              {s}
            </label>
          ))}
        </div>
        <button disabled={busy}>Create API key</button>
      </form>

      {createdSecret && (
        <div className="previewresult" role="status">
          <strong>Save your new API key now — shown once only:</strong>
          <p className="recordvalue">{createdSecret}</p>
          <button
            type="button"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(createdSecret);
                setMessage('API key copied to clipboard.');
              } catch {
                setMessage('Clipboard unavailable; copy the key manually.');
              }
            }}
          >
            Copy API key
          </button>
        </div>
      )}

      {loading ? (
        <p role="status">Loading API keys…</p>
      ) : (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Prefix</th>
                <th>Scopes</th>
                <th>Usage</th>
                <th>Last used</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {keys.length === 0 ? (
                <tr>
                  <td colSpan={7}>No developer API keys created yet.</td>
                </tr>
              ) : (
                keys.map((k) => (
                  <tr key={k.id}>
                    <td>{k.name}</td>
                    <td>
                      <code>{k.key_prefix}…</code>
                    </td>
                    <td>{k.scopes.join(', ')}</td>
                    <td>{k.usage_count}</td>
                    <td>{k.last_used_at ? new Date(k.last_used_at).toLocaleString() : 'Never'}</td>
                    <td>{k.revoked_at ? 'Revoked' : k.active ? 'Active' : 'Expired'}</td>
                    <td>
                      {k.active && (
                        <button type="button" className="danger" disabled={busy} onClick={() => setRevokeTarget(k)}>
                          Revoke
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      <details className="accountpanel">
        <summary>CLI quick reference</summary>
        <p className="muted">Run from repository root with Python 3.11+ and httpx installed:</p>
        <pre className="previewresult">
          {`python cli/nexora_cli.py --url ${window.location.origin} --api-key <key> whoami\npython cli/nexora_cli.py --url ${window.location.origin} --api-key <key> domains list`}
        </pre>
      </details>

      {message && (
        <p role="status" className="feedback">
          {message}
        </p>
      )}

      <ConfirmDialog
        open={revokeTarget !== null}
        title="Revoke API key"
        message={revokeTarget ? `Revoke API key '${revokeTarget.name}' (${revokeTarget.key_prefix}…)? Existing scripts using it will immediately receive HTTP 401.` : ''}
        confirmLabel="Confirm revoke"
        danger
        busy={busy}
        onConfirm={() => void confirmRevoke()}
        onCancel={() => setRevokeTarget(null)}
      />
    </section>
  );
}
