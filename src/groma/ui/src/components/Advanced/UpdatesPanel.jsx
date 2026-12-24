/**
 * UpdatesPanel.jsx -- Settings > Updates: the running version and an Update button (admins only).
 *
 * The server does not update itself: it leaves a request for a helper on the host (scripts/update_helper.py),
 * which pulls the source and rebuilds the container. See src/groma/server_update.py.
 */
import { useState, useEffect, useCallback } from 'react';
import { useApp } from '../../AppContext';
import { api } from '../../api';
import { Panel } from './Panel';
import { confirmAction } from '../../kit';

const STATE_TEXT = {
  idle: 'Up to date with the last check',
  requested: 'Waiting for the update helper (it looks every minute)',
  running: 'Updating: pulling the latest source and rebuilding',
  succeeded: 'Updated',
  failed: 'The last update failed',
  unknown: 'The update helper has not reported yet',
};

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '');
const commitText = (c) => (c ? `${c.commit} ${c.subject || ''}` : 'unknown');

export function UpdatesPanel({ onClose }) {
  const { toast } = useApp();
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showLog, setShowLog] = useState(false);

  const load = useCallback(() => api.serverUpdate.status().then(setStatus).catch(() => setStatus({ enabled: false, error: true })), []);
  useEffect(() => { load(); }, [load]);
  // While something is waiting or running, look again every few seconds. The server restarts at the end of an
  // update, so a failed poll then is expected: keep trying.
  const active = status && ['requested', 'running'].includes(status.state);
  useEffect(() => {
    if (!active) return undefined;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [active, load]);

  const ask = async (action) => {
    setBusy(true);
    try { setStatus(await api.serverUpdate.request(action)); toast(action === 'update' ? 'Update requested' : 'Check requested', 'success'); }
    catch (e) { toast(e.message, 'error'); }
    finally { setBusy(false); }
  };

  if (!status) return <Panel title="Updates" onClose={onClose}><div className="ins-muted">Loading…</div></Panel>;
  if (!status.enabled) {
    return (
      <Panel title="Updates" onClose={onClose}>
        <p>Groma {status.version} is running.</p>
        <div className="import-hint">
          Updating from this page is not set up on this server. For a Docker install, mount a folder shared with the
          host as <code>/updates</code>, set <code>GROMA_UPDATE_DIR=/updates</code>, and run
          <code> scripts/update_helper.py</code> on the host every minute from cron. The helper does the update; the
          container never gets control of Docker.
        </div>
      </Panel>
    );
  }
  const behind = status.behind;
  return (
    <Panel title="Updates" onClose={onClose}>
      <div className="updates-panel" aria-label="Updates">
        <p><b>{STATE_TEXT[status.state] || status.state}</b>{status.message && status.state !== 'idle' ? `: ${status.message}` : ''}</p>
        <table className="updates-table">
          <tbody>
            <tr><th scope="row">Version</th><td>{status.version}</td></tr>
            <tr><th scope="row">Running</th><td><code>{commitText(status.current)}</code></td></tr>
            <tr><th scope="row">Latest</th><td><code>{commitText(status.latest)}</code></td></tr>
            <tr><th scope="row">Behind</th><td>{behind == null ? 'unknown' : behind === 0 ? 'Up to date' : `${behind} change${behind === 1 ? '' : 's'}`}</td></tr>
            <tr><th scope="row">Last checked</th><td>{when(status.checked_at) || 'never'}</td></tr>
            {status.finished_at && <tr><th scope="row">Last update</th><td>{when(status.finished_at)}{status.requested_by ? ` by ${status.requested_by}` : ''}</td></tr>}
          </tbody>
        </table>
        {!status.helper_running && (
          <div className="import-hint">The update helper has not reported for over five minutes. Check its cron entry on the server.</div>
        )}
        <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
          <button type="button" className="nt-btn nt-btn-primary" disabled={busy || active || behind === 0}
            title={behind === 0 ? 'Already up to date' : 'Pull the latest version and restart the server'}
            onClick={async () => { if (await confirmAction({ title: 'Update Groma now?', confirm: 'Update',
              body: 'The server restarts and is unavailable for a minute or two.' })) ask('update'); }}>
            Update now</button>
          <button type="button" className="nt-btn" disabled={busy || active} onClick={() => ask('check')}>Check for updates</button>
          {status.log && <button type="button" className="nt-btn nt-btn-ghost" onClick={() => setShowLog(v => !v)}>{showLog ? 'Hide log' : 'Show log'}</button>}
        </div>
        {showLog && status.log && <pre className="updates-log">{status.log}</pre>}
      </div>
    </Panel>
  );
}
