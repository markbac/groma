/**
 * Header.jsx -- Top bar.
 * - Product/variant selector
 * - Live search (dispatches SET_SEARCH)
 * - Git status polling every 10s, refresh on commit
 * - Staged badge is clickable -> global commit modal
 * - Search (opens Ctrl+K), inbox, theme, help and account. Everything else is in the left-hand menu (#373).
 */

import { useEffect, useState, useCallback } from 'react';
import { useApp, useCan } from '../AppContext';
import { api } from '../api';
import { useNarrow } from '../kit';
import { Dialog } from './Dialog';
import './Header.css';

export default function Header({ onGlobalCommit, onHelp, onLogin, onInbox, onSearch, onMenu, menuOpen }) {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  const { products, activeProduct, activeVariant } = state;
  const [gitStatus, setGitStatus] = useState(null);
  const narrow = useNarrow();
  const [syncing, setSyncing] = useState(false);
  const [showNewProduct, setShowNewProduct] = useState(false);
  const [newProdId, setNewProdId] = useState('');
  const [newProdTitle, setNewProdTitle] = useState('');

  const refreshGitStatus = useCallback(() => {
    api.git.status().then(s => setGitStatus(s)).catch(() => {});
  }, []);

  useEffect(() => {
    refreshGitStatus();
    const id = setInterval(refreshGitStatus, 10_000);
    return () => clearInterval(id);
  }, [refreshGitStatus]);

  useEffect(() => {      // a change set started, switched or merged
    window.addEventListener('groma:tree-changed', refreshGitStatus);
    return () => window.removeEventListener('groma:tree-changed', refreshGitStatus);
  }, [refreshGitStatus]);

  useEffect(() => {
    if (state._lastCommit) refreshGitStatus();
  }, [state._lastCommit, refreshGitStatus]);

  const handleProductChange = (e) => {
    const p = products.find(p => p.id === e.target.value) ?? null;
    dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: p });
  };

  const handleCreateProduct = async () => {
    const id = newProdId.trim();
    const title = newProdTitle.trim() || id;
    if (!id) return;
    try {
      await api.products.create({ id, title, content: { description: '' } });
      const updated = await api.products.list();
      dispatch({ type: 'SET_PRODUCTS', payload: updated });
      const p = updated.find(p => p.id === id);
      if (p) dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: p });
      setShowNewProduct(false);
      setNewProdId(''); setNewProdTitle('');
      toast(`Product '${title}' created`, 'success');
    } catch (err) { toast(err.message, 'error'); }
  };

  // Shared remote (#348): pull, reload and validate, then push.
  const handleSync = async () => {
    setSyncing(true);
    try {
      const r = await api.git.sync();
      const problems = r.validation?.merge_errors ?? [];
      if (problems.length) {
        toast(`Synced, but the merge brought in ${problems.length} problem(s): `
          + [...new Set(problems.map(e => e.code))].join(', ') + '. Run Validate for details.', 'error', 8000);
      } else {
        toast(r.pushed ? 'Synced and pushed' : 'Up to date with the remote', 'success');
      }
      if (r.changed?.length) window.location.reload();
      else refreshGitStatus();
    } catch (err) {
      toast(err.message, 'error', 8000);
      refreshGitStatus();
    } finally {
      setSyncing(false);
    }
  };

  const currentUser = state.enums?._current_user || localStorage.getItem('groma:username') || 'user';
  const variants = activeProduct?.variants ?? [];
  // Saved but not committed (#383, #385): new, changed and staged item files, as `git status` lists them.
  const uncommitted = gitStatus?.items ?? [];
  const otherStaged = (gitStatus?.staged ?? []).filter(f => !uncommitted.some(i => i.path === f));

  const upstream = gitStatus?.upstream;

  return (<>
    <header className="nt-header header">
      {narrow && (
        <button type="button" className="nt-icon-btn" onClick={onMenu} aria-label="Menu" title="Menu"
          aria-expanded={!!menuOpen} aria-controls="main-menu">☰</button>
      )}
      <a className="nt-brand" href="#/requirements" aria-label="Groma: requirements"
        onClick={e => { e.preventDefault(); dispatch({ type: 'NAVIGATE', area: 'requirements' }); }}>
        <span className="nt-app-logo" aria-hidden="true">◈</span>
        <span className="nt-brand-app header-brand-name">Groma</span>
      </a>

      {/* In a narrow window this group and header-git move to a second row (Header.css). */}
      <div className="header-context">
        <select className="nt-select header-select" aria-label="Product" value={activeProduct?.id ?? ''} onChange={handleProductChange}>
          <option value="">Choose a product</option>
          {products.map(p => <option key={p.id} value={p.id}>{p.title || p.id}</option>)}
        </select>
        {variants.length > 0 && (
          <select className="nt-select header-select" aria-label="Variant" value={activeVariant ?? ''}
            onChange={e => dispatch({ type: 'SET_ACTIVE_VARIANT', payload: e.target.value || null })}>
            <option value="">All variants</option>
            {variants.map(v => <option key={v.id} value={v.id}>{v.title || v.id}</option>)}
          </select>
        )}
        {can('manage_modules') && (
          <button className="nt-btn nt-btn-ghost" onClick={() => setShowNewProduct(true)} title="Create a new product">+ Product</button>
        )}
      </div>

      {showNewProduct && (
        <Dialog title="New product" width={400} onClose={() => setShowNewProduct(false)} footer={<>
          <button className="nt-btn" onClick={() => setShowNewProduct(false)}>Cancel</button>
          <button className="nt-btn nt-btn-primary" onClick={handleCreateProduct} disabled={!newProdId.trim()}>Create</button>
        </>}>
          <div className="nt-field">
            <label htmlFor="new-product-id">ID</label>
            <input id="new-product-id" className="nt-input" value={newProdId} onChange={e => setNewProdId(e.target.value)}
              placeholder="ID (e.g. sensor-v1)" data-autofocus onKeyDown={e => e.key === 'Enter' && handleCreateProduct()} />
          </div>
          <div className="nt-field">
            <label htmlFor="new-product-title">Title</label>
            <input id="new-product-title" className="nt-input" value={newProdTitle} onChange={e => setNewProdTitle(e.target.value)}
              placeholder="Title (optional)" onKeyDown={e => e.key === 'Enter' && handleCreateProduct()} />
          </div>
        </Dialog>
      )}

      <button className="nt-btn header-search" onClick={onSearch} aria-label="Search items, decisions and actions (Ctrl+K)"
        title="Search items, decisions and actions (Ctrl+K)">
        <span aria-hidden="true">⌕</span>
        <span className="header-search-placeholder">Search items, decisions and actions</span>
        <span className="header-search-hint" aria-hidden="true">Ctrl+K</span>
      </button>

      <div className="header-git">
        {gitStatus?.changeset && (
          <a className="nt-pill header-changeset" href="#/requirements/changesets" title="You are working in this change set. Click to review it."
            onClick={e => { e.preventDefault(); dispatch({ type: 'NAVIGATE', area: 'requirements', tab: 'changesets' }); }}>⎇ Change set: {gitStatus.changeset}</a>
        )}
        {uncommitted.length > 0 && (
          <button className="nt-btn header-staged-badge"
            title={`Saved but not committed -- click to commit:\n${uncommitted.map(i => `${[i.id, i.title].filter(Boolean).join(' ') || i.path} (${i.state})`).join('\n')}`}
            onClick={() => onGlobalCommit?.()} disabled={!can('write')}>
            ↑ {uncommitted.length} uncommitted
          </button>
        )}
        {otherStaged.length > 0 && (
          <button className="nt-btn header-staged-badge" title={`Click to commit:\n${otherStaged.join('\n')}`}
            onClick={() => onGlobalCommit?.()} disabled={!can('write')}>
            ↑ {otherStaged.length} staged
          </button>
        )}
        {state.operatingMode && state.operatingMode !== 'local' && (
          <span className="nt-pill" title="Operating mode">{state.operatingMode}</span>
        )}
        {gitStatus?.sync?.remotes?.length > 0 && can('write') && (
          <button className="nt-btn" disabled={syncing} aria-busy={syncing || undefined} onClick={handleSync}
            title={`Sync with ${gitStatus.sync.upstream || gitStatus.sync.remotes[0]}: pull, then push your commits`}>
            {syncing ? 'Syncing…' : '⇅ Sync'}
            {gitStatus.sync.behind > 0 && ` ↓${gitStatus.sync.behind}`}
            {gitStatus.sync.ahead > 0 && ` ↑${gitStatus.sync.ahead}`}
          </button>
        )}
      </div>

      <div className="nt-actions">
        {!narrow && <button type="button" className="nt-btn nt-btn-ghost" onClick={onInbox} aria-label="Inbox" title="Inbox">✉ <span className="header-wide">Inbox</span></button>}
        {!narrow && (
          <button type="button" className="nt-btn nt-btn-ghost" onClick={onLogin} aria-label="Account" title="Account: log in or switch server">
            👤 <span className="header-wide">{currentUser}</span></button>
        )}
        {/* About's Help button clicks #groma-help, so it stays in the page when the menu holds Help instead. */}
        <button type="button" className="nt-icon-btn" id="groma-help" hidden={narrow} onClick={onHelp}
          title="Help & templates (press ?)" aria-label="Help">?</button>
        {/* Light/dark, colour and spacing: the UI kit's Appearance panel (nt.js) */}
        <button type="button" className="nt-icon-btn" data-nt-appearance aria-label="Appearance" title="Appearance">◐</button>
        {/* The Neutralino mark: opens About (name, version, description and kit version) */}
        <button type="button" className="nt-icon-btn nt-suite-mark" data-nt-about aria-label="About" title="About"><svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M8.5 25V7l5.1 5.6M23.5 7v18l-5.1-5.6"/><circle cx="16" cy="16" r="3.4"/><ellipse cx="16" cy="16" rx="13.4" ry="5" transform="rotate(-24 16 16)" stroke="var(--nt-accent)" strokeWidth="1.8"/></svg></button>
      </div>
    </header>
    {/* A server that shares a branch with clones (#354): why changes are paused, or not getting through. */}
    {upstream && upstream.level !== 'ok' && (
      <div role={upstream.paused ? 'alert' : 'status'} className={`nt-callout ${upstream.paused ? 'nt-callout-bad' : 'nt-callout-warn'}`}>
        {!upstream.paused && <strong>Not in step with the remote. </strong>}{upstream.message}
      </div>
    )}
  </>);
}
