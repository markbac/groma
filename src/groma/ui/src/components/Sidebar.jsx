/**
 * Sidebar.jsx
 * Two top-level sections:
 *   1. Requirements  -- sub-tabs: Reqs (product tree) | Principles | Decisions | Modules
 *   2. Task Mgmt     -- Kanban board (column-per-state, grouped by person or team)
 */

import { useState, useEffect, useCallback, useRef } from 'react';
import { useApp, useCan } from '../AppContext';
import { api } from '../api';
import ResolveDialog from './ResolveDialog';
import { DECISION_TABS, PENDING_STATUSES, decisionStatusLabel } from '../decisions';
import { labelOf } from '../labels';
import { parentOf, candidateParents, canMoveUnder } from '../treeMove';
import { childTypes, createNew, familyTypes } from '../createItem';
import { forgetUnsaved, mayLeave } from '../unsaved';
import './Sidebar.css';
import { Dialog } from './Dialog';
import { askText } from './TextPrompt';
import { confirmAction } from '../kit';
import { useProductScope } from './ProductScope';

const DOMAIN_COLOURS = {
  need: '#64748b', sensing: '#0ea5e9', comms: '#a855f7', power: '#f59e0b',
  mechanical: '#f97316', thermal: '#fb7185', industrial: '#e879f9',
  security: '#e11d48', safety: '#fcd34d', compliance: '#475569',
  ux: '#10b981', manufacture: '#84cc16', identity: '#06b6d4',
  firmware: '#8b5cf6', data: '#f472b6', cost: '#34d399', system: '#94a3b8',
};

const TYPE_META = {
  theme:           { icon: '🎯', colour: '#6e40c9', label: 'Theme' },
  initiative:      { icon: '🚀', colour: '#1f6feb', label: 'Initiative' },
  epic:            { icon: '📦', colour: '#388bfd', label: 'Epic' },
  feature:         { icon: '✨', colour: '#56d364', label: 'Feature' },
  story:           { icon: '📖', colour: '#79c0ff', label: 'Story' },
  task:            { icon: '✅', colour: '#d2a8ff', label: 'Task' },
  bug:             { icon: '🐛', colour: '#ff7b72', label: 'Bug' },
  spike:           { icon: '🔬', colour: '#ffa657', label: 'Spike' },
  stakeholder_need:{ icon: '👤', colour: '#e3b341', label: 'Stakeholder Need' },
  functional:      { icon: '⚙️',  colour: '#388bfd', label: 'Functional' },
  performance:     { icon: '📈', colour: '#56d364', label: 'Performance' },
  security:        { icon: '🔒', colour: '#ff7b72', label: 'Security' },
  safety:          { icon: '⚠️',  colour: '#ffa657', label: 'Safety' },
  interface:       { icon: '🔌', colour: '#79c0ff', label: 'Interface' },
  compliance:      { icon: '📋', colour: '#e3b341', label: 'Compliance' },
  constraint:      { icon: '🚧', colour: '#8b949e', label: 'Constraint' },
  operational:     { icon: '🏭', colour: '#d2a8ff', label: 'Operational' },
  physical:        { icon: '📐', colour: '#6e40c9', label: 'Physical' },
};


function StatusBadge({ status, reqType, stale }) {
  const { state } = useApp();
  const label = labelOf.status(status, reqType, state.hierarchy);
  // In a narrow tree the pill becomes the label's initials (#395, #449), so it never depends on colour alone;
  // the label stays in the tooltip and for screen readers.
  const initials = label.split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase();
  const title = stale ? `${label}, but the text changed after it was approved` : label;
  return <span className={`badge badge-${status} tree-status`} title={title}>
    <span className="tree-status-text">{title}</span><span className="tree-status-full" aria-hidden="true">{label}</span>
    <span className="tree-status-short" aria-hidden="true">{initials}</span>{stale && <span aria-hidden="true">&nbsp;⚠</span>}</span>;
}

// ---------------------------------------------------------------------------
// Context menu
// ---------------------------------------------------------------------------
function ContextMenu({ x, y, node, onClose, onAction }) {
  const ref = useRef(null);
  useEffect(() => {
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) onClose(); };
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [onClose]);

  const can = useCan();
  const items = [
    { label: '+ Add child',   action: 'add_child', needs: 'write' },
    { label: '+ Add sibling', action: 'add_sibling', needs: 'write' },
    { label: '⧉ Clone',       action: 'clone', needs: 'write' },
    { label: '⇄ Move to...',  action: 'move', needs: 'write' },
    // An item in the "Not in any product" group can join the product on screen (#387).
    ...(node.unassigned ? [{ label: '⊕ Add to this product', action: 'assign', needs: 'write' }] : []),
    { label: '⟳ History',     action: 'history' },
    { label: '✕ Delete',      action: 'delete', danger: true, needs: 'delete' },
  ].filter(i => !i.needs || can(i.needs));
  return (
    <div ref={ref} className="ctx-menu" style={{ top: y, left: x }}>
      {items.map(i => (
        <button key={i.action}
          className={`ctx-item ${i.danger ? 'ctx-item-danger' : ''}`}
          onClick={() => { onAction(node, i.action, { x, y }); onClose(); }}>
          {i.label}
        </button>
      ))}
    </div>
  );
}

// Which type a new child should have: offered by the server from the parent's type.
// Choose a new parent for ``node``. Targets the hierarchy does not allow are listed but disabled, with the reason.
function MovePicker({ node, tree, rules, parentUid, onClose, onPick }) {
  const [query, setQuery] = useState('');
  const q = query.trim().toLowerCase();
  const rows = candidateParents(tree).filter(({ node: t }) =>
    !q || t.id?.toLowerCase().includes(q) || t.title?.toLowerCase().includes(q));
  return (
    <Dialog title={`Move ${node.id} to...`} label={`Move ${node.id}`} onClose={onClose}>
          <input data-autofocus className="nt-input move-search" placeholder="Search by ID or title..." aria-label="Search parents"
            value={query} onChange={e => setQuery(e.target.value)} />
          <ul className="move-list" role="listbox" aria-label="New parent">
            {!q && (
              <li>
                <button className="move-option" disabled={!parentUid} onClick={() => onPick(null)}
                  title={parentUid ? '' : `${node.id} is already at the top level`}>
                  <span className="move-id mono">(top level)</span>
                  <span className="move-title">No parent</span>
                </button>
              </li>
            )}
            {rows.map(({ node: t, depth }) => {
              const verdict = canMoveUnder(node, t, rules, parentUid);
              return (
                <li key={t.uid}>
                  <button className="move-option" role="option" aria-selected="false" disabled={!verdict.ok}
                    title={verdict.reason} style={{ paddingLeft: 10 + depth * 12 }} onClick={() => onPick(t)}>
                    <span className="move-id mono">{t.id}</span>
                    <span className="move-title">{t.title}</span>
                    {!verdict.ok && <span className="move-why">{verdict.reason}</span>}
                  </button>
                </li>
              );
            })}
            {q && rows.length === 0 && <li className="move-empty">No matches</li>}
          </ul>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Tree node
// ---------------------------------------------------------------------------
function TreeNode({ node, depth = 0, onContextMenu, onAddChild, path, forceOpen = false, dnd }) {
  const row = useRef(null);
  const { state, dispatch } = useApp();
  const [open, setOpen] = useState(depth < 1 || forceOpen);
  const [dropHint, setDropHint] = useState(null);   // 'ok' | 'no' while something is dragged over
  const hasChildren = node.children?.length > 0;
  const isSelected  = state.selectedUid === node.uid;
  const isDirty     = state.dirtyUids.has(node.uid);
  const isModule    = node._is_module_group;
  const meta        = TYPE_META[node.req_type] || {};
  const accent      = meta.colour || (node.domain ? (DOMAIN_COLOURS[node.domain] || 'transparent') : 'transparent');

  useEffect(() => { if (forceOpen) setOpen(true); }, [forceOpen]);
  // Show the selected item: open what it is under, and scroll to it (#434).
  const onPath = path.has(node.uid);
  useEffect(() => { if (onPath) setOpen(true); }, [onPath]);
  useEffect(() => { if (isSelected) row.current?.scrollIntoView?.({ block: 'nearest' }); }, [isSelected]);
  const canHaveChildren = !isModule && !node.module && (childTypes(state.hierarchy, node.req_type)?.length ?? 1) > 0;

  // Only the arrow opens and closes; clicking an item selects it (#434). A group has nothing to select.
  const toggle = (e) => { e.stopPropagation(); if (hasChildren) setOpen(o => !o); };
  const click = (e) => {
    e.stopPropagation();
    if (isModule) toggle(e);
    else dispatch({ type: 'SELECT', uid: node.uid, artefactType: 'requirement' });
  };
  const keyDown = (e) => {
    if (e.target !== e.currentTarget) return;      // a key for the button in the row
    const rows = [...e.currentTarget.closest('[role="tree"]').querySelectorAll('[role="treeitem"]')];
    const at = rows.indexOf(e.currentTarget);
    const go = {
      Enter: () => click(e), ' ': () => click(e),
      ArrowDown: () => rows[at + 1]?.focus(), ArrowUp: () => rows[at - 1]?.focus(),
      Home: () => rows[0].focus(), End: () => rows[rows.length - 1].focus(),
      ArrowRight: () => { if (hasChildren && !open) setOpen(true); else if (hasChildren) rows[at + 1]?.focus(); },
      ArrowLeft: () => {
        if (hasChildren && open) setOpen(false);
        else rows.slice(0, at).reverse().find(r => Number(r.getAttribute('aria-level')) <= depth)?.focus();
      },
    }[e.key];
    if (go && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); go(); }
  };
  const draggable = !!dnd && !isModule && !node.module;
  const dragStart = (e) => {
    e.stopPropagation();
    e.dataTransfer?.setData?.('text/plain', node.uid);
    if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move';
    dnd.start(node);
  };
  const dragOver = (e) => {
    if (!dnd || isModule || !dnd.dragging()) return;
    e.preventDefault(); e.stopPropagation();
    const ok = dnd.verdict(node).ok;
    if (e.dataTransfer) e.dataTransfer.dropEffect = ok ? 'move' : 'none';
    setDropHint(ok ? 'ok' : 'no');
  };
  const drop = (e) => {
    if (!dnd || !dnd.dragging()) return;
    e.preventDefault(); e.stopPropagation();
    setDropHint(null);
    dnd.drop(node);
  };
  const rightClick = (e) => {
    if (isModule) return;
    e.preventDefault(); e.stopPropagation();
    onContextMenu(e.clientX, e.clientY, node);
  };

  return (
    <div className="tree-node-wrapper">
      <div ref={row} className={`tree-node ${isSelected ? 'tree-node--selected' : ''} ${isModule ? 'tree-node--module-group' : ''}${dropHint ? ` tree-node--drop-${dropHint}` : ''}`}
        style={{ paddingLeft: 12 + depth * 16, borderLeft: `3px solid ${accent}` }}
        onClick={click} onKeyDown={keyDown} onContextMenu={rightClick}
        draggable={draggable || undefined} onDragStart={draggable ? dragStart : undefined} onDragEnd={draggable ? () => dnd.end() : undefined}
        onDragOver={dragOver} onDragLeave={() => setDropHint(null)} onDrop={drop}
        role="treeitem" aria-level={depth + 1} aria-selected={isSelected} aria-expanded={hasChildren ? open : undefined} tabIndex={0}>
        <span className="tree-node-toggle" onClick={toggle}>
          {hasChildren ? (open ? '▾' : '▸') : <span style={{ opacity: 0 }}>▸</span>}
        </span>
        {meta.icon && <span className="tree-type-icon" title={meta.label}>{meta.icon}</span>}
        {isModule && <span className="tree-module-pill" title={node._is_unassigned_group ? 'Items no product includes yet: right-click one to add it to this product' : 'Shared module'}>{node._is_unassigned_group ? 'none' : 'mod'}</span>}
        <span className="tree-node-id mono">{node.id}</span>
        <span className="tree-node-title" title={`${node.id} ${node.title}`}>{node.title}</span>
        {node.suspect_count > 0 && (
          <span className="tree-node-suspect" title={`${node.suspect_count} suspect link(s): an upstream item changed`}>⚠ {node.suspect_count}</span>
        )}
        {node.progress_pct != null && hasChildren && (
          <span className="tree-node-progress" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12 }}
            title={labelOf.progress(node)}>
            <span role="progressbar" aria-label={`${node.id} progress`} aria-valuenow={Math.round(node.progress_pct)} aria-valuemin={0} aria-valuemax={100}
              style={{ width: 34, height: 4, background: 'var(--nt-border)', borderRadius: 2, overflow: 'hidden', display: 'inline-block' }}>
              <span style={{ display: 'block', height: '100%', width: `${node.progress_pct}%`, background: 'var(--nt-ok)' }} />
            </span>{Math.round(node.progress_pct)}%
          </span>
        )}
        {isDirty && <span className="tree-node-dirty" title="Unsaved">●</span>}
        {onAddChild && canHaveChildren && (
          <button type="button" className="nt-btn nt-btn-ghost tree-node-add" tabIndex={isSelected ? 0 : -1} aria-label={`Add child to ${node.id}`} title="Add child"
            onClick={e => { e.stopPropagation(); onAddChild(node); }}>+</button>
        )}
        {!isModule && <StatusBadge status={node.status} reqType={node.req_type} stale={node.approval_stale} />}
      </div>
      {open && hasChildren && (
        <div className="tree-children">
          {node.children.map(c => (
            <TreeNode key={c.uid} node={c} depth={depth + 1} onContextMenu={onContextMenu} onAddChild={onAddChild} path={path} forceOpen={forceOpen} dnd={dnd} />
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// History overlay
// ---------------------------------------------------------------------------
function HistoryOverlay({ uid, data, onClose }) {
  return (
    <Dialog title={`History: ${uid}`} width={560} onClose={onClose}>
          {data.in_file?.map((h, i) => (
            <div key={i} className="hist-row">
              <span className="mono" style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>v{h.version}</span>
              <span style={{ color: 'var(--nt-muted)', fontSize: 12 }}>{h.date?.slice(0, 10)}</span>
              <span style={{ fontSize: 12 }}>{h.summary}</span>
              {h.commit_sha && <span className="mono" style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>{h.commit_sha}</span>}
            </div>
          ))}
          {data.git?.map((g, i) => (
            <div key={`g${i}`} className="hist-row" style={{ borderTop: i === 0 ? '1px solid var(--nt-border)' : undefined }}>
              <span className="mono" style={{ fontSize: 12, color: 'var(--nt-accent)' }}>{g.sha?.slice(0, 7)}</span>
              <span style={{ color: 'var(--nt-muted)', fontSize: 12 }}>{g.date?.slice(0, 10)}</span>
              <span style={{ fontSize: 12 }}>{g.subject}</span>
            </div>
          ))}
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// 1a. Requirements tree panel
// ---------------------------------------------------------------------------
export function RequirementsPanel({ family } = {}) {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  const { activeProduct, activeVariant, searchQuery } = state;
  const [tree, setTree]       = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState(null);
  const [ctxMenu, setCtxMenu] = useState(null);
  const [moving, setMoving] = useState(null);       // the node whose parent is being chosen
  const [rules, setRules] = useState(null);         // allowed_children per type, from the server
  const dragged = useRef(null);
  const [histUid, setHistUid] = useState(null);
  const [histData, setHistData] = useState(null);
  const [showModulePanel, setShowModulePanel] = useState(false);
  const [availableModules, setAvailableModules] = useState([]);
  const [expandAll, setExpandAll] = useState(false);

  const loadSeq = useRef(0);
  const load = useCallback(async () => {
    if (!activeProduct) return;
    const seq = ++loadSeq.current;
    setLoading(true); setError(null);
    try {
      const data = await api.products.tree(activeProduct.id, activeVariant);
      if (seq === loadSeq.current) setTree(data);
    } catch (err) {
      if (seq === loadSeq.current) setError(err.message);
    } finally {
      if (seq === loadSeq.current) setLoading(false);
    }
  }, [activeProduct, activeVariant]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    window.addEventListener('groma:tree-changed', load);
    return () => window.removeEventListener('groma:tree-changed', load);
  }, [load]);

  const openModulePanel = async () => {
    try { const mods = await api.modules.list(); setAvailableModules(Array.isArray(mods) ? mods : []); }
    catch { setAvailableModules([]); }
    setShowModulePanel(true);
  };

  const filterNode = (node, q) => {
    const lq = q.toLowerCase();
    const match = node.id?.toLowerCase().includes(lq) || node.title?.toLowerCase().includes(lq);
    const kids  = (node.children || []).map(c => filterNode(c, q)).filter(Boolean);
    return (match || kids.length) ? { ...node, children: kids, _forceOpen: true } : null;
  };

  // Requirements and work items each have their own area (#373): show only this family at the top level.
  // A module holds requirements, so it has no place among the work (#448); the "Not in any product" group shows its own.
  const isFamily = (node) => labelOf.family(node.req_type, state.hierarchy) === family;
  const familyTree = !family ? tree : tree.map(n => (n._is_module_group ? { ...n, children: (n.children || []).filter(isFamily) } : n))
    .filter(n => (n._is_module_group ? n.children.length > 0 || (family === 'requirement' && !n._is_unassigned_group) : isFamily(n)));
  const displayTree = searchQuery ? familyTree.map(n => filterNode(n, searchQuery)).filter(Boolean) : familyTree;

  const createReq = (parent = null, types = null, type = null) => createNew(
    { types: types || familyTypes(state.hierarchy, family || 'requirement').filter(t => t !== 'issue'),
      type: type || types?.[0] || (family === 'work' ? 'theme' : 'functional'), parent },
    { dispatch, toast, hierarchy: state.hierarchy, product: activeProduct?.id });

  // Ask the server which types may sit under this one.
  const addChild = async (node) => {
    let types = [];
    try { types = (await api.hierarchy.children(node.req_type || 'functional'))?.allowed_children || []; }
    catch (err) { toast(err.message, 'error'); return; }
    if (types.length === 0) { toast(`${labelOf.type(node.req_type, state.hierarchy)} items cannot have children`, 'info'); return; }
    await createReq(node, types);
  };

  // The hierarchy rules decide which parents are offered; fetched when first needed.
  const loadRules = async () => {
    if (rules) return rules;
    try { const h = await api.hierarchy.get(); setRules(h.hierarchy || {}); return h.hierarchy || {}; }
    catch (err) { toast(err.message, 'error'); return null; }
  };

  // Re-parent ``node`` under ``target`` (a tree node, or null for the top level).
  const moveItem = async (node, target) => {
    if (state.dirtyUids.has(node.uid)) { toast(`Save or discard your changes to ${node.id} before moving it`, 'error'); return; }
    try {
      await api.requirements.update(node.uid, { parentId: target ? target.uid : null });
      window.dispatchEvent(new Event('groma:tree-changed'));
      window.dispatchEvent(new CustomEvent('groma:item-changed', { detail: { uid: node.uid } }));
      toast(target ? `Moved ${node.id} under ${target.id}` : `Moved ${node.id} to the top level`, 'success');
    } catch (err) { toast(err.message, 'error'); }
  };

  const dnd = {
    start: (node) => { dragged.current = node; loadRules(); },
    end: () => { dragged.current = null; },
    dragging: () => !!dragged.current,
    verdict: (target) => canMoveUnder(dragged.current, target, rules, parentOf(tree, dragged.current?.uid)?.uid ?? null),
    drop: async (target) => {
      const node = dragged.current; dragged.current = null;
      const known = rules || await loadRules();
      if (!node || !known) return;
      const verdict = canMoveUnder(node, target, known, parentOf(tree, node.uid)?.uid ?? null);
      if (!verdict.ok) { toast(verdict.reason, 'error'); return; }
      await moveItem(node, target);
    },
  };

  // Dropping on the empty part of the tree makes the item a top-level one.
  const dropOnTree = async (e) => {
    const node = dragged.current;
    if (!node || e.target !== e.currentTarget) return;
    e.preventDefault(); dragged.current = null;
    if (!parentOf(tree, node.uid)) { toast(`${node.id} is already at the top level`, 'info'); return; }
    await moveItem(node, null);
  };

  const handleCtx = async (node, action) => {
    if (action === 'add_child')   { await addChild(node); }
    else if (action === 'assign') {
      try { await api.products.addItem(activeProduct.id, node.uid); await load(); toast(`${node.id} is now in ${activeProduct.title || activeProduct.id}`, 'success'); }
      catch (err) { toast(err.message, 'error'); }
    }
    else if (action === 'move') { if (await loadRules()) setMoving(node); }
    else if (action === 'add_sibling') {
      await createReq(parentOf(tree, node.uid), [node.req_type || 'functional']);
    } else if (action === 'clone') {
      if (!await mayLeave()) return;
      try { const c = await api.requirements.clone(node.uid); dispatch({ type: 'SELECT', uid: c.uid, artefactType: 'requirement' }); await load(); toast(`Cloned as ${c.id}`, 'success'); }
      catch (err) { toast(err.message, 'error'); }
    } else if (action === 'delete') {
      if (!await confirmAction({ title: `Delete ${node.id}?`, confirm: 'Delete', danger: true })) return;
      try { await api.requirements.delete(node.uid); forgetUnsaved(node.uid); dispatch({ type: 'DESELECT' }); await load(); toast('Deleted', 'info'); }
      catch (err) { toast(err.message, 'error'); }
    } else if (action === 'history') {
      try { const h = await api.requirements.history(node.uid); setHistUid(node.id); setHistData(h); }
      catch (err) { toast(err.message, 'error'); }
    }
  };

  const path = new Set();      // the uids above the selected item
  for (let p = parentOf(tree, state.selectedUid); p; p = parentOf(tree, p.uid)) path.add(p.uid);

  if (!activeProduct) return (
    <div className="sidebar-empty">
      <div style={{ fontSize: 28, marginBottom: 8, opacity: 0.4 }}>◈</div>
      <div style={{ fontWeight: 600, marginBottom: 6 }}>Choose a product</div>
      <div style={{ fontSize: 13, color: 'var(--nt-muted)', lineHeight: 1.6, marginBottom: 12, textAlign: 'center' }}>
        Pick one from the product list in the top bar, or create one with <strong>+ Product</strong>.
        The last product you used opens next time.
      </div>
    </div>
  );
  if (loading && tree.length === 0) return <div className="sidebar-loading"><div className="nt-spinner" /></div>;
  if (error)   return (
    <div className="sidebar-error">
      <div>{error}</div>
      <button className="nt-btn" style={{ marginTop: 8 }} onClick={load}>Retry</button>
    </div>
  );

  return (
    <>
      {/* Toolbar */}
      <div className="tree-toolbar">
        {can('write') && <button className="nt-btn nt-btn-ghost tree-toolbar-btn" onClick={() => createReq()}
          title={family === 'work' ? 'New work item' : 'New requirement'}>+ New</button>}
        {can('manage_modules') && family !== 'work' && <button className="nt-btn nt-btn-ghost tree-toolbar-btn" onClick={openModulePanel}
          title="Include a shared requirement module in this product">⊕ Module</button>}
        <div style={{ flex: 1 }} />
        <button className="nt-btn nt-btn-ghost tree-toolbar-btn"
          title={expandAll ? "Collapse all" : "Expand all"} aria-label={expandAll ? "Collapse all" : "Expand all"}
          onClick={() => setExpandAll(v => !v)}>
          {expandAll ? '⊟' : '⊞'}
        </button>
        <button className="nt-btn nt-btn-ghost tree-toolbar-btn" onClick={load} title="Refresh tree"
          aria-label="Refresh tree">↺</button>
      </div>
      <div className="tree-filter">
        <input className="nt-input" type="search" aria-label="Filter the tree" placeholder="Filter by id or title"
          value={searchQuery || ''} onChange={e => dispatch({ type: 'SET_SEARCH', payload: e.target.value })} />
      </div>

      {/* Module include panel */}
      {showModulePanel && (
        <div className="module-include-panel">
          <div className="module-include-header">
            <span>Include a requirement module</span>
            <button className="nt-btn nt-btn-ghost"
              onClick={() => setShowModulePanel(false)}>✕</button>
          </div>
          <div className="module-include-hint">
            Modules are shared, versioned sets of requirements (e.g. a comms-security baseline)
            that appear in the tree labelled <span className="tree-module-pill" style={{ display: 'inline' }}>mod</span> and
            are managed independently of this product. Multiple products can include the same module.
          </div>
          {availableModules.length === 0 ? (
            <div className="module-include-empty">
              <div>No modules found in <code>requirements/modules/</code>.</div>
              <div style={{ marginTop: 4, fontSize: 12 }}>
                CLI: <code>req import &lt;module-id&gt; --product {activeProduct.id}</code>
              </div>
            </div>
          ) : availableModules.map(mod => {
            const alreadyIncluded = tree.some(n => n._is_module_group && n.module === mod.id);
            return (
              <div key={mod.id} className="module-include-item">
                <div className="module-include-item-meta">
                  <span className="mono" style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>{mod.id}</span>
                  <span style={{ fontSize: 12, fontWeight: 600, marginLeft: 8 }}>{mod.title || mod.id}</span>
                  {mod.version && <span style={{ fontSize: 12, color: 'var(--nt-accent)', marginLeft: 6 }}>v{mod.version}</span>}
                </div>
                {mod.description && <div style={{ fontSize: 12, color: 'var(--nt-subtle-text)', marginTop: 2 }}>{mod.description}</div>}
                <button
                  className={`nt-btn ${alreadyIncluded ? '' : 'nt-btn-primary'}`}
                  style={{ marginTop: 6 }}
                  disabled={alreadyIncluded}
                  onClick={async () => {
                    if (alreadyIncluded) return;
                    try {
                      await api.modules.include(activeProduct.id, mod.id);
                      await load();
                      toast(`Module '${mod.id}' included`, 'success');
                    } catch {
                      toast(`CLI: req import ${mod.id} --product ${activeProduct.id}`, 'info', 7000);
                    }
                    setShowModulePanel(false);
                  }}
                >
                  {alreadyIncluded ? '✓ Already included' : '⊕ Include'}
                </button>
              </div>
            );
          })}
        </div>
      )}

      {!familyTree.length && !showModulePanel && (
        <div className="sidebar-empty">
          <div>{family === 'work' ? 'No work items yet.' : 'No requirements yet.'}</div>
          {can('write') && <button className="nt-btn" style={{ marginTop: 8 }} onClick={() => createReq()}>{family === 'work' ? '+ New work item' : '+ New requirement'}</button>}
        </div>
      )}
      {searchQuery && familyTree.length > 0 && !displayTree.length && <div className="sidebar-empty">No matches for <em>{searchQuery}</em></div>}

      <div className="tree-container" role="tree" onClick={() => setCtxMenu(null)}
        onDragOver={(e) => { if (dragged.current && e.target === e.currentTarget) e.preventDefault(); }} onDrop={dropOnTree}>
        {displayTree.map(node => (
          <TreeNode key={node.uid} node={node} forceOpen={expandAll || !!searchQuery} dnd={dnd} path={path} onAddChild={can('write') ? addChild : null}
            onContextMenu={(x, y, n) => setCtxMenu({ x, y, node: n })} />
        ))}
      </div>
      {ctxMenu && <ContextMenu x={ctxMenu.x} y={ctxMenu.y} node={ctxMenu.node}
        onClose={() => setCtxMenu(null)} onAction={handleCtx} />}
      {moving && <MovePicker node={moving} tree={tree} rules={rules} parentUid={parentOf(tree, moving.uid)?.uid ?? null}
        onClose={() => setMoving(null)} onPick={(t) => { const n = moving; setMoving(null); moveItem(n, t); }} />}
      {histData && <HistoryOverlay uid={histUid} data={histData}
        onClose={() => { setHistData(null); setHistUid(null); }} />}
    </>
  );
}

// ---------------------------------------------------------------------------
// 1c. Decisions: one list, by status. A decision that is still needed is Pending (stored as `proposed`).
// ---------------------------------------------------------------------------
const PENDING = PENDING_STATUSES;

export function DecisionsList() {
  const can = useCan();
  const { state, dispatch, toast } = useApp();
  const [items, setItems]     = useState([]);
  const [tab, setTab]         = useState('proposed');
  const [loading, setLoading] = useState(false);
  const [accepting, setAccepting] = useState(null);

  const scope = useProductScope();
  const load = useCallback(() => {
    setLoading(true);
    api.decisions.list(scope.product ? { product: scope.product } : {}).then(setItems).catch(() => {}).finally(() => setLoading(false));
  }, [scope.product]);
  // Reload when something is saved elsewhere, so an accepted decision moves on at once (#440).
  useEffect(() => { load(); }, [load, state._lastCommit]);
  useEffect(() => {
    window.addEventListener('groma:tree-changed', load);
    return () => window.removeEventListener('groma:tree-changed', load);
  }, [load]);

  const inTab = (d, t) => !t || (t === 'proposed' ? PENDING.includes(d.status) : decisionStatusLabel(d.status).toLowerCase() === t);
  const shown = items.filter(d => inTab(d, tab));

  const create = async () => {
    if (!await mayLeave()) return;
    const title = await askText('What has to be decided', { title: 'New decision', okLabel: 'Create', placeholder: 'e.g. Which radio to use' });
    if (!title) return;
    try {
      const t = await api.decisions.create({ title });
      dispatch({ type: 'SELECT', uid: t.uid, artefactType: 'decision' });
      setTab('proposed'); load();
    } catch (err) { toast(err.message, 'error'); }
  };

  return (
    <div className="tbds-panel" data-testid="decisions-list">
      {accepting && (
        <ResolveDialog tbd={accepting} onClose={() => setAccepting(null)}
          onResolved={async body => {
            await api.decisions.accept(accepting.uid, body);
            setAccepting(null); window.dispatchEvent(new Event('groma:tree-changed')); toast('Decision accepted', 'success');
          }} />
      )}
      <div className="list-panel-toolbar" style={{ gap: 4, flexWrap: 'wrap' }}>
        {can('write') && <button className="nt-btn nt-btn-primary list-new-btn" onClick={create}>+ New decision</button>}
        <a className="nt-btn nt-btn-ghost list-new-btn" href={api.exports.adrUrl()} download title="Every decision as an architecture decision record">Export ADRs</a>
        {scope.control}
      </div>
      <div className="tbds-filter" role="tablist" aria-label="Decision status">
        {DECISION_TABS.map(([s, label]) => (
          <button key={s} role="tab" aria-selected={tab === s} className={`tbds-filter-btn ${tab === s ? 'active' : ''}`}
            onClick={() => setTab(s)}>
            {label} <span className="tbds-filter-count">{items.filter(d => inTab(d, s)).length}</span>
          </button>
        ))}
      </div>
      {loading && !items.length && <div className="sidebar-loading"><div className="nt-spinner" /></div>}
      {!loading && !shown.length && <div className="sidebar-empty">Nothing here.</div>}
      {shown.map(t => (
        <div key={t.uid} className={`list-item ${state.selectedUid === t.uid ? 'list-item--selected' : ''}`}
          onClick={() => dispatch({ type: 'SELECT', uid: t.uid, artefactType: 'decision' })}>
          <div className="list-item-header">
            <span className="list-item-id mono">{t.id}</span>
            <span className={`badge badge-${PENDING.includes(t.status) ? 'proposed' : t.status}`}>{decisionStatusLabel(t.status)}</span>
            {t.in_progress && <span className="badge" title="Someone is working on this decision">Being worked on</span>}
            {PENDING.includes(t.status) && can('write') ? (
              <button
                className="nt-btn nt-btn-ghost"
                style={{ marginLeft: 'auto' }}
                title="Accept this decision"
                onClick={e => { e.stopPropagation(); setAccepting(t); }}>
                Accept
              </button>
            ) : null}
          </div>
          <div className="list-item-title">{t.title}</div>
          <div className="list-item-meta">
            {[t.owner, t.due && `Needed by ${t.due}`, t.aliases?.length && `was ${t.aliases.join(', ')}`,
              t.affected_requirements?.length && `${t.affected_requirements.length} item${t.affected_requirements.length === 1 ? '' : 's'} waiting`]
              .filter(Boolean).join(' · ')}
          </div>
        </div>
      ))}
    </div>
  );
}
