/**
 * UsersPanel.jsx -- Settings > Users (#392): list accounts, add one, reset a password, change a role.
 * The server allows these to administrators only; the tab is shown to roles that may manage users.
 */
import { useCallback, useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import { Panel } from './Advanced/Panel';
import { askText } from './TextPrompt';

const ROLES = [['admin', 'Administrator'], ['editor', 'Editor'], ['viewer', 'Viewer']];

export function UsersPanel({ onClose }) {
  const { state } = useApp();
  // Without logins there are no accounts to list, and asking for them would only open the login drawer (#446).
  if (state.operatingMode && state.operatingMode !== 'server') return <NoUsers onClose={onClose} mode={state.operatingMode} />;
  return <Accounts onClose={onClose} />;
}

function NoUsers({ onClose, mode }) {
  return (
    <Panel title="Users" onClose={onClose} width={640}>
      <p role="note">{mode === 'local'
        ? 'This repository is used by one person on this computer, so nobody logs in and there are no accounts to manage.'
        : 'Everybody works in their own clone of this repository, so there are no accounts here: who may change it is decided by the git host.'}</p>
      <p>Accounts and roles belong to a Groma server.{' '}
        <a href="https://github.com/markbac/groma/blob/main/docs/USER_GUIDE.md#61-authentication-modes" target="_blank" rel="noreferrer">How to set up a server with logins</a></p>
    </Panel>
  );
}

function Accounts({ onClose }) {
  const { toast } = useApp();
  const [users, setUsers] = useState(null);
  const [error, setError] = useState(null);
  const [form, setForm] = useState({ username: '', full_name: '', email: '', password: '', role: 'editor' });
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.auth.listUsers().then(u => { setUsers(u); setError(null); }).catch(e => { setUsers([]); setError(e.message); });
  }, []);
  useEffect(() => { load(); }, [load]);

  const add = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.auth.createUser(form);
      toast.success(`Added ${form.username}`);
      setForm({ username: '', full_name: '', email: '', password: '', role: 'editor' });
      load();
    } catch (err) { toast.error(err.message); } finally { setBusy(false); }
  };

  const setRole = async (u, role) => {
    try { await api.auth.updateUser(u.username, { role }); toast.success(`${u.username} is now ${role}`); load(); }
    catch (err) { toast.error(err.message); load(); }
  };

  const resetPassword = async (u) => {
    const password = await askText(`New password for ${u.username} (at least 8 characters)`, { okLabel: 'Set password', secret: true });
    if (!password) return;
    try { await api.auth.updateUser(u.username, { password }); toast.success(`Password changed for ${u.username}`); }
    catch (err) { toast.error(err.message); }
  };

  const field = (key, label, type = 'text') => (
    <label className="users-field">{label}
      <input className="nt-input" type={type} value={form[key]} onChange={e => setForm(f => ({ ...f, [key]: e.target.value }))}
        required={key === 'username' || key === 'password'} minLength={key === 'password' ? 8 : undefined}
        autoComplete={key === 'password' ? 'new-password' : 'off'} />
    </label>
  );

  return (
    <Panel title="Users" onClose={onClose} width={640}>
      {error && <div className="ins-error" role="alert">{error}. Log in as an administrator to manage users.</div>}
      {users === null && <div className="panel-loading"><div className="nt-spinner" /></div>}
      {users && users.length > 0 && (
        <table className="users-table" aria-label="Users">
          <thead><tr><th align="left">User</th><th align="left">Email</th><th align="left">Role</th><th /></tr></thead>
          <tbody>
            {users.map(u => (
              <tr key={u.username}>
                <td><span className="mono">{u.username}</span>{u.full_name && u.full_name !== u.username && <div className="text-muted">{u.full_name}</div>}</td>
                <td>{u.email}</td>
                <td>
                  <select className="nt-select" aria-label={`Role of ${u.username}`} value={u.role} onChange={e => setRole(u, e.target.value)}>
                    {ROLES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </select>
                </td>
                <td><button className="nt-btn nt-btn-ghost" onClick={() => resetPassword(u)}>Reset password</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {users && users.length === 0 && !error && <div className="ins-muted">No accounts yet. The first one you add is an administrator.</div>}
      <form className="users-add" onSubmit={add} aria-label="Add a user">
        <h4>Add a user</h4>
        <div className="users-grid">
          {field('username', 'Username')}
          {field('full_name', 'Full name')}
          {field('email', 'Email', 'email')}
          {field('password', 'Password', 'password')}
          <label className="users-field">Role
            <select className="nt-select" value={form.role} onChange={e => setForm(f => ({ ...f, role: e.target.value }))}>
              {ROLES.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
        </div>
        <button className="nt-btn nt-btn-primary" type="submit" disabled={busy}>{busy ? 'Adding...' : 'Add user'}</button>
      </form>
    </Panel>
  );
}
