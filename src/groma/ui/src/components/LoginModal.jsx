/**
 * LoginModal.jsx -- Multi-user Login & Remote Server Connection Modal.
 */

import { useState, useEffect } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import { Drawer } from './Advanced/Panel';

export function LoginModal({ onClose, onLoginSuccess }) {
  const { toast } = useApp();
  const [serverUrl, setServerUrl] = useState(localStorage.getItem('groma:server_url') || '');
  const [username, setUsername] = useState(localStorage.getItem('groma:username') || '');
  const [password, setPassword] = useState('');
  const [currentUser, setCurrentUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.auth.me()
      .then(u => setCurrentUser(u))
      .catch(() => setCurrentUser(null))
      .finally(() => setLoading(false));
  }, []);

  const handleLogin = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      // Save custom server URL if provided
      if (serverUrl.trim()) {
        localStorage.setItem('groma:server_url', serverUrl.trim());
      } else {
        localStorage.removeItem('groma:server_url');
      }

      const res = await api.auth.login(username.trim(), password.trim());
      // Same-origin sessions use HttpOnly cookies. Only a custom server URL keeps a bearer token in the browser.
      if (serverUrl.trim()) localStorage.setItem('groma:auth_token', res.access_token);
      else localStorage.removeItem('groma:auth_token');
      localStorage.setItem('groma:username', res.user.username);
      toast.success(`Logged in successfully as ${res.user.full_name || res.user.username}`);
      if (onLoginSuccess) onLoginSuccess(res.user);
      else window.location.reload();
      onClose();
    } catch (err) {
      setError(err.message || 'Login failed. Check server URL and credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    try { await api.auth.logout(); } catch { /* the cookies expire on their own */ }
    localStorage.removeItem('groma:auth_token');
    toast.info('Logged out');
    setCurrentUser(null);
    window.location.reload();
  };

  return (
    <Drawer title="Server login and connection" onClose={onClose} raw>
        {loading ? (
          <div className="panel-loading"><div className="nt-spinner" /></div>
        ) : (
          <div className="panel-body" style={{ padding: 16 }}>
            {currentUser && currentUser.authenticated && (
              <div style={{
                background: 'var(--nt-surface)',
                border: '1px solid var(--nt-border)',
                borderRadius: 6,
                padding: 14,
                marginBottom: 16
              }}>
                <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--nt-text)' }}>
                  Active User: {currentUser.full_name || currentUser.username}
                </div>
                <div style={{ fontSize: 12, color: 'var(--nt-subtle-text)', margin: '4px 0 10px' }}>
                  Role: <span className="mono" style={{ color: 'var(--nt-accent)' }}>{currentUser.role}</span> | Username: <span className="mono">{currentUser.username}</span>
                </div>
                <button className="nt-btn nt-btn-danger" onClick={handleLogout}>
                  Logout
                </button>
              </div>
            )}

            {error && (
              <div style={{
                background: 'var(--nt-bad-bg)',
                color: 'var(--nt-bad)',
                padding: '8px 12px',
                borderRadius: 4,
                marginBottom: 12,
                fontSize: 12
              }}>
                ⚠️ {error}
              </div>
            )}

            <form onSubmit={handleLogin} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span>Backend Server URL (optional for remote backend):</span>
                <input
                  type="url"
                  className="nt-input mono"
                  value={serverUrl}
                  onChange={e => setServerUrl(e.target.value)}
                  placeholder="http://192.168.1.100:8765 (leave empty for local)"
                />
              </label>

              <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span>Username:</span>
                <input
                  type="text"
                  className="nt-input"
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  placeholder="e.g. admin or your username"
                  required
                />
              </label>

              <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                <span>Password:</span>
                <input
                  type="password"
                  className="nt-input"
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  placeholder="Enter password"
                  required
                />
              </label>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
                <button type="button" className="nt-btn nt-btn-ghost" onClick={onClose}>Cancel</button>
                <button type="submit" className="nt-btn nt-btn-primary" disabled={submitting}>
                  {submitting ? 'Authenticating…' : 'Login'}
                </button>
              </div>
            </form>
          </div>
        )}
    </Drawer>
  );
}
