import { useEffect, useState, type FormEvent } from 'react';
import { errorText, request } from './managementApi';

export type Account = {
  id: number;
  email: string;
  is_admin: boolean;
  display_name?: string | null;
  email_verified?: boolean;
  is_active?: boolean;
  created_at?: string | null;
};

type SessionRow = {
  session_id: string;
  user_agent: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  current: boolean;
};

export default function AccountSettings({
  token,
  account,
  onAccountUpdate,
  onTokenRotate,
  onLogoutAll,
}: {
  token: string;
  account: Account;
  onAccountUpdate: (next: Account) => void;
  onTokenRotate: (nextToken: string) => void;
  onLogoutAll: () => void;
}) {
  const [displayName, setDisplayName] = useState(account.display_name || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    setDisplayName(account.display_name || '');
  }, [account.display_name]);

  useEffect(() => {
    const controller = new AbortController();
    request<SessionRow[]>(token, '/auth/sessions', 'GET', undefined, controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) setSessions(rows);
      })
      .catch(() => {});
    return () => controller.abort();
  }, [token, revision]);

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      const updated = await request<Account>(token, '/auth/profile', 'PATCH', {
        display_name: displayName,
      });
      onAccountUpdate(updated);
      setMessage('Profile updated.');
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function requestVerification() {
    setBusy(true);
    setMessage('');
    try {
      const res = await request<{ message?: string; status: string }>(token, '/auth/verify-email/request', 'POST');
      setMessage(res.message || `Verification status: ${res.status}`);
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage('');
    try {
      const res = await request<{ access_token: string }>(token, '/auth/change-password', 'POST', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      onTokenRotate(res.access_token);
      setCurrentPassword('');
      setNewPassword('');
      setMessage('Password changed. Previous sessions are no longer valid.');
      setRevision((v) => v + 1);
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function revokeSession(sessionId: string) {
    setBusy(true);
    setMessage('');
    try {
      await request(token, '/auth/sessions/' + encodeURIComponent(sessionId), 'DELETE');
      setRevision((v) => v + 1);
      setMessage('Session revoked.');
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  async function revokeAllSessions() {
    setBusy(true);
    setMessage('');
    try {
      await request(token, '/auth/logout-all', 'POST');
      onLogoutAll();
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="management" id="security">
      <div className="sectiontag">ACCOUNT &amp; SECURITY</div>
      <h3>Profile and security settings</h3>

      <div className="accountpanel">
        <div className="accountbar">
          <div>
            <strong>{account.email}</strong>
            <p className="muted">
              Email status: {account.email_verified ? 'Verified' : 'Unverified'}
              {account.created_at ? ` · Joined ${new Date(account.created_at).toLocaleDateString()}` : ''}
            </p>
          </div>
          {!account.email_verified && (
            <button type="button" disabled={busy} onClick={() => void requestVerification()}>
              Request verification
            </button>
          )}
        </div>

        <form onSubmit={saveProfile}>
          <label htmlFor="profile-display-name">Display name</label>
          <input
            id="profile-display-name"
            maxLength={80}
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="Your name or team label"
          />
          <button disabled={busy}>Save profile</button>
        </form>
      </div>

      <details className="accountpanel">
        <summary>Change password</summary>
        <form onSubmit={changePassword}>
          <label htmlFor="current-password">Current password</label>
          <input
            id="current-password"
            type="password"
            autoComplete="current-password"
            minLength={12}
            maxLength={128}
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
          />
          <label htmlFor="new-password">New password</label>
          <input
            id="new-password"
            type="password"
            autoComplete="new-password"
            minLength={12}
            maxLength={128}
            required
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
          <button disabled={busy}>Change password</button>
        </form>
      </details>

      <div className="accountpanel">
        <div className="accountbar">
          <h4>Active sessions</h4>
          <button type="button" className="danger" disabled={busy} onClick={() => void revokeAllSessions()}>
            Sign out all sessions
          </button>
        </div>
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Session</th>
                <th>Last active</th>
                <th>Expires</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {sessions.length === 0 ? (
                <tr>
                  <td colSpan={4}>No active server sessions recorded.</td>
                </tr>
              ) : (
                sessions.map((s) => (
                  <tr key={s.session_id}>
                    <td>
                      {s.session_id.slice(0, 8)} {s.current ? '(Current)' : ''}
                    </td>
                    <td>{new Date(s.last_seen_at).toLocaleString()}</td>
                    <td>{new Date(s.expires_at).toLocaleDateString()}</td>
                    <td>
                      {s.current ? (
                        <span className="muted">Current</span>
                      ) : (
                        <button type="button" disabled={busy} onClick={() => void revokeSession(s.session_id)}>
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
      </div>

      {message && (
        <p role="status" className="feedback">
          {message}
        </p>
      )}
    </section>
  );
}
