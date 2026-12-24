/**
 * RepoModal.jsx -- Modal for switching active repository or initializing a new repository.
 */

import { Panel } from './Advanced/Panel';
import { useState, useEffect } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';

export function RepoModal({ onClose, onRepoChanged }) {
  const { toast } = useApp();
  const [tab, setTab] = useState('details'); // 'details' | 'switch' | 'init': opens on the first tab (#396)
  const [repoInfo, setRepoInfo] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  // Switch form state
  const [switchPath, setSwitchPath] = useState('');

  // Init form state
  const [initPath, setInitPath] = useState('');
  const [initRepoId, setInitRepoId] = useState('');
  const [initTitle, setInitTitle] = useState('');
  const [initMode, setInitMode] = useState('defaults');

  // Edit Details state
  const [editTitle, setEditTitle] = useState('');
  const [editDesc, setEditDesc] = useState('');

  useEffect(() => {
    api.repo.get()
      .then(info => {
        setRepoInfo(info);
        setSwitchPath(info.path || '');
        setEditTitle(info.repo_title || '');
        setEditDesc(info.repo_description || '');
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const handleSaveDetails = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await api.config.update({ repo_title: editTitle.trim(), repo_description: editDesc.trim() });
      toast.success('Repository title and overarching description updated!');
      const updatedInfo = await api.repo.get();
      setRepoInfo(updatedInfo);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };


  const handleSwitch = async (e) => {
    e.preventDefault();
    if (!switchPath.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.repo.switch(switchPath.trim());
      toast.success(`Switched repository to: ${res.repo_title || res.repo_id}`);
      if (onRepoChanged) onRepoChanged();
      else window.location.reload();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleInit = async (e) => {
    e.preventDefault();
    if (!initPath.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.repo.init({
        path: initPath.trim(),
        repo_id: initRepoId.trim() || undefined,
        title: initTitle.trim() || undefined,
        mode: initMode,
      });
      toast.success(`Initialized and loaded repository: ${res.repo_title || res.repo_id}`);
      if (onRepoChanged) onRepoChanged();
      else window.location.reload();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Panel title="Repository" onClose={onClose} wide raw>

        {loading ? (
          <div className="panel-loading"><div className="nt-spinner" /></div>
        ) : (
          <div className="panel-body" style={{ padding: 16 }}>
            {/* Active Repo Info Card */}
            {repoInfo && (
              <div style={{
                background: 'var(--nt-surface)',
                border: '1px solid var(--nt-border)',
                borderRadius: 6,
                padding: '12px 14px',
                marginBottom: 16
              }}>
                <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--nt-text)' }}>
                  Active: {repoInfo.repo_title} <span className="mono" style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>({repoInfo.repo_id})</span>
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--nt-subtle-text)', margin: '4px 0 8px', wordBreak: 'break-all' }}>
                  {repoInfo.path}
                </div>
                <div style={{ display: 'flex', gap: 16, fontSize: 12, color: 'var(--nt-muted)' }}>
                  <span>📋 {repoInfo.requirements_count} requirements</span>
                  <span>💡 {repoInfo.principles_count} principles</span>
                  <span>{repoInfo.decisions_count} decisions ({repoInfo.tbds_count} pending)</span>
                </div>
              </div>
            )}

            {/* Sub-navigation tabs */}
            <div style={{ display: 'flex', gap: 8, borderBottom: '1px solid var(--nt-border)', marginBottom: 16 }}>
              <button
                className={`nt-btn ${tab === 'details' ? 'nt-btn-primary' : 'nt-btn-ghost'}`}
                style={{ borderRadius: '4px 4px 0 0' }}
                onClick={() => { setTab('details'); setError(null); }}
              >
                Repo Details & Description
              </button>
              <button
                className={`nt-btn ${tab === 'switch' ? 'nt-btn-primary' : 'nt-btn-ghost'}`}
                style={{ borderRadius: '4px 4px 0 0' }}
                onClick={() => { setTab('switch'); setError(null); }}
              >
                Switch Repository
              </button>
              <button
                className={`nt-btn ${tab === 'init' ? 'nt-btn-primary' : 'nt-btn-ghost'}`}
                style={{ borderRadius: '4px 4px 0 0' }}
                onClick={() => { setTab('init'); setError(null); }}
              >
                Init New Repository
              </button>
            </div>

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

            {tab === 'details' ? (
              <form onSubmit={handleSaveDetails} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span>Repository Title:</span>
                  <input
                    type="text"
                    className="nt-input"
                    value={editTitle}
                    onChange={e => setEditTitle(e.target.value)}
                    placeholder="e.g. IoT Environmental Sensor Platform"
                    required
                  />
                </label>

                <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span>Overarching Repository Description (Start of PDF Export):</span>
                  <textarea
                    className="nt-textarea"
                    rows={5}
                    value={editDesc}
                    onChange={e => setEditDesc(e.target.value)}
                    placeholder="Enter an overarching summary of this repository, its architecture, business goals, and operational scope..."
                    style={{ resize: 'vertical' }}
                  />
                </label>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
                  <button type="button" className="nt-btn nt-btn-ghost" onClick={onClose}>Cancel</button>
                  <button type="submit" className="nt-btn nt-btn-primary" disabled={submitting}>
                    {submitting ? 'Saving…' : 'Save Details'}
                  </button>
                </div>
              </form>
            ) : tab === 'switch' ? (
              <form onSubmit={handleSwitch} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span>Target Repository Path:</span>
                  <input
                    type="text"
                    className="nt-input mono"
                    value={switchPath}
                    onChange={e => setSwitchPath(e.target.value)}
                    placeholder="e.g. C:\projects\my-req-repo"
                    required
                  />
                </label>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
                  <button type="button" className="nt-btn nt-btn-ghost" onClick={onClose}>Cancel</button>
                  <button type="submit" className="nt-btn nt-btn-primary" disabled={submitting}>
                    {submitting ? 'Switching…' : 'Switch Repository'}
                  </button>
                </div>
              </form>
            ) : (
              <form onSubmit={handleInit} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span>New Repository Directory Path:</span>
                  <input
                    type="text"
                    className="nt-input mono"
                    value={initPath}
                    onChange={e => setInitPath(e.target.value)}
                    placeholder="e.g. C:\projects\new-product-reqs"
                    required
                  />
                </label>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                  <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <span>Repo ID (slug):</span>
                    <input
                      type="text"
                      className="nt-input"
                      value={initRepoId}
                      onChange={e => setInitRepoId(e.target.value)}
                      placeholder="e.g. medical-device-v1"
                    />
                  </label>
                  <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <span>Repo Title:</span>
                    <input
                      type="text"
                      className="nt-input"
                      value={initTitle}
                      onChange={e => setInitTitle(e.target.value)}
                      placeholder="e.g. Medical Device V1"
                    />
                  </label>
                </div>

                <label style={{ fontSize: 12, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span>Template & Scaffold Mode:</span>
                  <select
                    className="nt-select header-select"
                    value={initMode}
                    onChange={e => setInitMode(e.target.value)}
                  >
                    <option value="defaults">Engineering Defaults (Principles + Enums + Workflows)</option>
                    <option value="blank">Blank Repository</option>
                  </select>
                </label>

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 8 }}>
                  <button type="button" className="nt-btn nt-btn-ghost" onClick={onClose}>Cancel</button>
                  <button type="submit" className="nt-btn nt-btn-primary" disabled={submitting}>
                    {submitting ? 'Initializing…' : 'Initialize Repository'}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
    </Panel>
  );
}
