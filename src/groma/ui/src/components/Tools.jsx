/**
 * Tools.jsx -- Panels and modals for power-user features:
 *   BulkUpdatePanel, GlobalCommitModal
 */

import { Panel } from './Advanced/Panel';
import { useState, useEffect, useCallback } from 'react';
import { useApp } from '../AppContext';
import { labelOf } from '../labels';
import { api } from '../api';
import './Tools.css';
import { Dialog } from './Dialog';
import { VersionStep, useVersionStep } from './VersionStep';
import { useProductScope } from './ProductScope';
import { resolveWorkflow } from '../workflow';

// ---------------------------------------------------------------------------
// Bulk update panel
// ---------------------------------------------------------------------------
/** The statuses the items' own workflows have, each with whether every one of ``items`` may move there now. */
export function bulkStatuses(items, state) {
  const out = new Map();
  for (const r of items) {
    const { states = [], transitions = {} } = resolveWorkflow(r.req_type, state.hierarchy, state.workflow) || {};
    for (const s of states) {
      const entry = out.get(s.id) || { id: s.id, label: s.label || labelOf.plain(s.id), can: 0 };
      if (s.id === r.status || (transitions[r.status] || []).includes(s.id)) entry.can += 1;
      out.set(s.id, entry);
    }
  }
  return [...out.values()].map(s => ({ id: s.id, label: s.label, ok: s.can === items.length }));
}

export function BulkUpdatePanel({ onClose, onDone }) {
  const { state, toast } = useApp();
  const { enums } = state;
  const scope = useProductScope();
  const [reqs, setReqs] = useState([]);
  const [selected, setSelected] = useState(new Set());
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [fields, setFields] = useState({ status: '', priority: '', owner: '' });
  const [filterStatus, setFilterStatus] = useState('');

  useEffect(() => {
    setLoading(true);
    setSelected(new Set());
    const params = scope.product ? { product: scope.product } : {};
    api.requirements.list(params)
      .then(data => setReqs(data.filter(r => !r.deleted)))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [scope.product]);

  const inUse = [...new Set(reqs.map(r => r.status))];
  // A status every ticked item may move to now; the others are listed as not possible for all of them (#438).
  const chosen = reqs.filter(r => selected.has(r.uid));
  const statusChoices = bulkStatuses(chosen, state);
  const filtered = filterStatus ? reqs.filter(r => r.status === filterStatus) : reqs;
  const allSelected = filtered.length > 0 && filtered.every(r => selected.has(r.uid));

  const toggle = (uid) => setSelected(s => { const n = new Set(s); n.has(uid) ? n.delete(uid) : n.add(uid); return n; });
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(filtered.map(r => r.uid)));

  const handleApply = async () => {
    const uids = [...selected];
    if (!uids.length) { toast('No requirements selected', 'info'); return; }
    const patch = {};
    if (fields.status)   patch.status   = fields.status;
    if (fields.priority) patch.priority = fields.priority;
    if (fields.owner)    patch.owner    = fields.owner;
    if (!Object.keys(patch).length) { toast('No fields to update', 'info'); return; }

    setBusy(true);
    try {
      const res = await api.requirements.bulk({ uids, fields: patch, summary: 'Bulk update' });
      toast(`Updated ${res.count} requirement(s)`, 'success');
      window.dispatchEvent(new Event('groma:tree-changed'));
      onDone?.();
      onClose();
    } catch (err) { toast(err.message, 'error'); }
    finally { setBusy(false); }
  };

  return (
    <Panel title={`Bulk edit (${selected.size} selected)`} onClose={onClose} wide raw>
        <div className="panel-body" style={{ gap: 8 }}>

          {/* Fields to set */}
          <div className="bulk-fields">
            <div className="field-group" style={{ flex: 1 }}>
              <label className="field-label" htmlFor="bulk-status">Set Status</label>
              <select className="nt-select" id="bulk-status" value={fields.status} onChange={e => setFields(f => ({ ...f, status: e.target.value }))}>
                <option value="">{chosen.length ? '— no change —' : '— tick items first —'}</option>
                {statusChoices.map(s => <option key={s.id} value={s.id} disabled={!s.ok}>{s.label}{s.ok ? '' : ' (not for every ticked item)'}</option>)}
              </select>
            </div>
            <div className="field-group" style={{ flex: 1 }}>
              <label className="field-label" htmlFor="bulk-priority">Set Priority</label>
              <select className="nt-select" id="bulk-priority" value={fields.priority} onChange={e => setFields(f => ({ ...f, priority: e.target.value }))}>
                <option value="">— no change —</option>
                {(enums?.priority || []).map(p => <option key={p} value={p}>{labelOf.plain(p)}</option>)}
              </select>
            </div>
            <div className="field-group" style={{ flex: 1 }}>
              <label className="field-label" htmlFor="bulk-owner">Set Owner</label>
              <input className="nt-input" id="bulk-owner" value={fields.owner} onChange={e => setFields(f => ({ ...f, owner: e.target.value }))} placeholder="username or email" />
            </div>
          </div>

          {/* Filter bar */}
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {scope.control}
            <span style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>Filter:</span>
            {['', ...inUse].map(s => (
              <button
                key={s}
                className={`tbds-filter-btn ${filterStatus === s ? 'active' : ''}`}
                onClick={() => setFilterStatus(s)}
              >{s ? labelOf.status(s, null, state.hierarchy) : 'All'}</button>
            ))}
          </div>

          {/* Requirement list */}
          {loading
            ? <div className="panel-loading"><div className="nt-spinner" /></div>
            : (
              <div className="bulk-list">
                <div className="bulk-list-header">
                  <input type="checkbox" checked={allSelected} onChange={toggleAll} aria-label="Select all" style={{ width: 'auto' }} />
                  <span style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>Select all ({filtered.length})</span>
                </div>
                {filtered.map(r => (
                  <label key={r.uid} className={`bulk-row ${selected.has(r.uid) ? 'bulk-row--selected' : ''}`}>
                    <input type="checkbox" checked={selected.has(r.uid)} onChange={() => toggle(r.uid)} style={{ width: 'auto', flexShrink: 0 }} />
                    <span className="mono" style={{ fontSize: 12, width: 110, flexShrink: 0 }}>{r.id}</span>
                    <span style={{ fontSize: 12, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.title}</span>
                    <span className={`badge badge-${r.status}`} style={{ flexShrink: 0 }}>{labelOf.status(r.status, r.req_type, state.hierarchy)}</span>
                  </label>
                ))}
              </div>
            )
          }

          <button
            className="nt-btn nt-btn-primary"
            style={{ width: '100%' }}
            onClick={handleApply}
            disabled={busy || !selected.size}
          >
            {busy ? <span className="nt-spinner" /> : `Apply to ${selected.size} requirement(s)`}
          </button>
        </div>
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Global commit modal (#385): every saved, uncommitted item, ticked, committed together
// ---------------------------------------------------------------------------
const STATE_LABEL = { new: 'New', modified: 'Changed', staged: 'Staged', deleted: 'Deleted' };

export function GlobalCommitModal({ onClose, onDone, staged = [], items = [] }) {
  const { toast, dispatch } = useApp();
  const live = items.filter(i => !i.deleted);
  const [picked, setPicked] = useState(() => new Set(live.map(i => i.uid)));
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const otherStaged = staged.filter(f => !items.some(i => i.path === f));
  const version = useVersionStep(live.filter(i => picked.has(i.uid) && !i.uid.startsWith('file:')).map(i => i.uid));
  const nothing = live.length === 0 && otherStaged.length === 0;


  const toggleOne = (uid) => setPicked(prev => {
    const next = new Set(prev);
    if (next.has(uid)) next.delete(uid); else next.add(uid);
    return next;
  });
  const allOn = live.length > 0 && picked.size === live.length;

  const handleCommit = async () => {
    if (!message.trim()) { toast('Commit message required', 'info'); return; }
    if (live.length && !picked.size) { toast('Tick at least one item to commit', 'info'); return; }
    setBusy(true);
    try {
      const uids = live.length ? live.filter(i => picked.has(i.uid)).map(i => i.uid) : [];
      const result = await api.git.commit({ message: message.trim(), uids, increment: version.step });
      const n = result.committed?.length || uids.length;
      toast(n ? `Committed ${n} item${n === 1 ? '' : 's'}: ${result.commit_sha?.slice(0, 7)}`
        : `Committed: ${result.commit_sha?.slice(0, 7)}`, 'success');
      dispatch({ type: 'COMMITTED' });
      onDone?.();
      onClose();
    } catch (err) { toast(err.message, 'error'); }
    finally { setBusy(false); }
  };

  return (
    <Dialog title="Commit changes" width={560} onClose={() => !busy && onClose()} footer={<>
          <button className="nt-btn" onClick={onClose}>Cancel</button>
          <button className="nt-btn nt-btn-primary" onClick={handleCommit}
            disabled={busy || nothing || !message.trim() || (live.length > 0 && !picked.size)}>
            {busy ? <span className="nt-spinner" /> : live.length ? `Commit ${picked.size}` : 'Commit'}
          </button>
    </>}>
          {nothing && <div className="ins-muted">Everything is committed.</div>}
          {live.length > 0 && (
            <div className="field-group">
              <label className="field-label" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <input type="checkbox" aria-label="Select all" checked={allOn}
                  onChange={() => setPicked(allOn ? new Set() : new Set(live.map(i => i.uid)))} />
                {picked.size} of {live.length} item{live.length === 1 ? '' : 's'} selected
              </label>
              <div className="staged-file-list" style={{ maxHeight: 260, overflowY: 'auto' }}>
                {live.map(i => (
                  <label key={i.uid} className="staged-file" style={{ display: 'flex', gap: 8, alignItems: 'center', cursor: 'pointer' }}>
                    <input type="checkbox" checked={picked.has(i.uid)} onChange={() => toggleOne(i.uid)}
                      aria-label={`Commit ${i.id || i.title || i.path}`} />
                    {i.id && <span className="mono">{i.id}</span>}
                    <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={i.path || i.title}>{i.title || i.path}</span>
                    <span className="ins-pill amber">{STATE_LABEL[i.state] || i.state}</span>
                  </label>
                ))}
              </div>
            </div>
          )}
          {!live.length && otherStaged.length > 0 && (
            <div className="staged-file-list">
              {otherStaged.map(f => <div key={f} className="staged-file mono">{f}</div>)}
            </div>
          )}
          <div className="field-group">
            <label className="field-label" htmlFor="global-commit-message">Commit message</label>
            <input className="nt-input"
              id="global-commit-message"
              value={message}
              onChange={e => setMessage(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleCommit()}
              placeholder="Brief description of the changes"
              data-autofocus
            />
          </div>
          {live.length > 0 && <VersionStep {...version} />}
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Vocabularies panel -- manage controlled lists in enums.yaml
// ---------------------------------------------------------------------------
export function VocabulariesPanel({ onClose }) {
  const { state, dispatch, toast } = useApp();
  const [enums, setEnums] = useState(null);
  const [saving, setSaving] = useState(false);
  const [activeVocab, setActiveVocab] = useState('tags');

  const VOCAB_SECTIONS = [
    { key: 'tags',        label: 'Tags',                hint: 'Labels applied to requirements, work items, principles and decisions. Use to group by theme, regulatory driver, etc.' },
    { key: 'team',        label: 'Teams',               hint: 'Used in Allocated To. Represents engineering teams or workstreams responsible for delivering requirements.' },
    { key: 'owner',       label: 'People',              hint: 'People list used in Owner, Approved By, and Reviewers fields. Use short identifiers (e.g. jane.smith or Systems Lead).' },
    { key: 'domain',      label: 'Domains',             hint: 'Requirement domain / area. Drives left-border colour coding in the tree and domain-split Markdown exports.' },
    { key: 'discipline',  label: 'Disciplines',         hint: 'Engineering discipline (FW, HW, Sys, Mfg, etc.). Used to allocate derived requirements to delivery teams.' },
    { key: 'component',   label: 'Components',          hint: 'Physical or logical component. Used to allocate requirements to system elements.' },
    { key: 'feature',     label: 'Features',            hint: 'Feature or workstream grouping. Useful for sprint/release planning views.' },
    { key: 'safety_class',label: 'Safety Classifications', hint: 'Safety integrity levels (SIL-1..4, ASIL-A..D, Cat-1..3, etc.). Used on safety-related requirements.' },
    { key: 'nfr_keys',    label: 'NFR Keys',            hint: 'Registered non-functional requirement metric names (e.g. latency_ms, accuracy_degc). Unregistered keys warn on validation.' },
  ];

  useEffect(() => {
    api.enums.repo().then(data => setEnums(data)).catch(() => toast('Could not load enums', 'error'));
  }, []);

  const getList = (key) => (enums?.[key] ?? []);

  const setList = (key, list) => setEnums(e => ({ ...e, [key]: list }));

  const addItem = (key, val) => {
    const v = val.trim();
    if (!v) return;
    const existing = getList(key);
    if (existing.includes(v)) { toast(`'${v}' already exists`, 'info'); return; }
    setList(key, [...existing, v]);
  };

  const removeItem = (key, val) => setList(key, getList(key).filter(i => i !== val));

  const renameItem = (key, oldVal, newVal) => {
    const v = newVal.trim();
    if (!v || v === oldVal) return;
    const existing = getList(key);
    if (existing.includes(v)) { toast(`'${v}' already exists`, 'info'); return; }
    setList(key, existing.map(i => i === oldVal ? v : i));
  };

  const handleSave = async () => {
    if (!enums) return;
    setSaving(true);
    try {
      const merged = await api.enums.updateRepo(enums);
      // Refresh app-wide enums
      const all = await api.enums.all();
      dispatch({ type: 'SET_ENUMS', payload: all });
      toast('Vocabularies saved', 'success');
    } catch (err) { toast(err.message, 'error'); }
    finally { setSaving(false); }
  };

  const current = VOCAB_SECTIONS.find(s => s.key === activeVocab);

  return (
    <Panel title="Vocabularies" onClose={onClose} wide raw actions={<><button className="nt-btn nt-btn-primary" onClick={handleSave} disabled={saving || !enums}>
              {saving ? <span className="nt-spinner" /> : 'Save'}
            </button></>}>

        {!enums
          ? <div className="panel-body"><div className="panel-loading"><div className="nt-spinner" /></div></div>
          : (
            <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
              {/* Left nav */}
              <div className="vocab-nav">
                {VOCAB_SECTIONS.map(s => (
                  <button
                    key={s.key}
                    className={`vocab-nav-item ${activeVocab === s.key ? 'active' : ''}`}
                    onClick={() => setActiveVocab(s.key)}
                  >
                    <span>{s.label}</span>
                    <span className="vocab-count">{getList(s.key).length}</span>
                  </button>
                ))}
              </div>

              {/* Right editor */}
              <div className="vocab-editor">
                <div className="vocab-editor-header">
                  <span className="vocab-editor-title">{current?.label}</span>
                  <span className="vocab-editor-hint">{current?.hint}</span>
                </div>
                <VocabItemList
                  items={getList(activeVocab)}
                  onAdd={val => addItem(activeVocab, val)}
                  onRemove={val => removeItem(activeVocab, val)}
                  onRename={(old, nw) => renameItem(activeVocab, old, nw)}
                  vocabKey={activeVocab}
                />
              </div>
            </div>
          )
        }
    </Panel>
  );
}

function VocabItemList({ items, onAdd, onRemove, onRename, vocabKey }) {
  const [newVal, setNewVal] = useState('');
  const [editing, setEditing] = useState(null); // index being edited
  const [editVal, setEditVal] = useState('');

  const commitAdd = () => {
    const v = newVal.trim();
    if (!v) return;
    onAdd(v);
    setNewVal('');
  };

  const commitRename = (old) => {
    onRename(old, editVal);
    setEditing(null);
  };

  return (
    <div className="vocab-list">
      {items.length === 0 && (
        <div className="vocab-empty">No entries yet. Add below.</div>
      )}
      {items.map((item, idx) => (
        <div key={item} className="vocab-item">
          {editing === idx ? (
            <input
              autoFocus
              value={editVal}
              onChange={e => setEditVal(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') commitRename(item);
                if (e.key === 'Escape') setEditing(null);
              }}
              onBlur={() => commitRename(item)}
              className="nt-input vocab-item-input"
            />
          ) : (
            <span
              className="vocab-item-label"
              onDoubleClick={() => { setEditing(idx); setEditVal(item); }}
              title="Double-click to rename"
            >{item}</span>
          )}
          <div className="vocab-item-actions">
            <button
              className="nt-btn nt-btn-ghost vocab-item-btn"
              title="Rename"
              onClick={() => { setEditing(idx); setEditVal(item); }}
            >✎</button>
            <button
              className="nt-btn nt-btn-ghost vocab-item-btn"
              style={{ color: 'var(--nt-bad)' }}
              title="Remove"
              onClick={() => onRemove(item)}
            >✕</button>
          </div>
        </div>
      ))}

      <div className="vocab-add">
        <input
          value={newVal}
          onChange={e => setNewVal(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && commitAdd()}
          placeholder={`Add ${vocabKey === 'nfr_keys' ? 'NFR key (e.g. latency_ms)' : 'new entry'}...`}
          className="nt-input vocab-add-input"
        />
        <button className="nt-btn nt-btn-primary" onClick={commitAdd} disabled={!newVal.trim()}>
          + Add
        </button>
      </div>
    </div>
  );
}
