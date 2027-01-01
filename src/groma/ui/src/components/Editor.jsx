/**
 * Editor.jsx -- Main panel: requirement / principle / decision editor.
 * All field sections from spec §10.4.
 */

import React, { cloneElement, isValidElement, useState, useEffect, useCallback, useRef, lazy, Suspense } from 'react';

// CodeMirror is loaded lazily so it never blocks initial render or tests.
// The plain textarea is always rendered first; CodeMirror replaces it once loaded.
// This also means the @uiw package is never part of the synchronous module graph,
// which prevents it from dragging in a second React copy at import time.
const CodeMirrorEditor = lazy(() =>
  import('@uiw/react-codemirror').then(mod => ({ default: mod.default }))
);
import { markdown } from '@codemirror/lang-markdown';
import { oneDark } from '@codemirror/theme-one-dark';
import { EditorView } from '@codemirror/view';

// Light theme for CodeMirror
const oneLight = EditorView.theme({
  '&': { background: '#ffffff', color: '#24292e' },
  '.cm-content': { caretColor: '#24292e' },
  '.cm-cursor': { borderLeftColor: '#24292e' },
  '.cm-selectionBackground, ::selection': { background: '#c8e1ff !important' },
  '.cm-gutters': { background: '#f6f8fa', borderRight: '1px solid #e1e4e8', color: '#6a737d' },
  '.cm-activeLineGutter': { background: '#fffbdd' },
  '.cm-activeLine': { background: '#fffbdd' },
  '.cm-line': { padding: '0 4px' },
}, { dark: false });
import { useApp, useCan } from '../AppContext';
import { TransitionDialog, getPath, isFilled } from './TransitionDialog';
import { ForceDialog, SuggestDialog, ruleBlock, rollupSummary } from './RuleDialogs';
import { WritingStrip } from './WritingCheck';
import { labelOf, movesInWords } from '../labels';
import { api } from '../api';
import { askText } from './TextPrompt';
import { createNew, fromTemplate, quickTypes } from '../createItem';
import { PlacementFields, principlesChanged } from './Principles';
import CommitModal from './CommitModal';
import ResolveDialog from './ResolveDialog';
import { ATTRIBUTE_LIST, DECISION_TABS, LINE_LIST, OPTION_LINES, SENSITIVITY_LINES, TRADEOFF_LINES, decisionStatusLabel, isPendingDecision } from '../decisions';
import ItemInsight, { StatusStrip, ApprovalSection } from './ItemInsight';
import { FieldHelp } from './Help';
import { AttachmentsSection, DiscussionSection as CommentsSection } from './Advanced';
import './Editor.css';
import { safeHtml } from '../sanitize';
import { buildBreadcrumb } from '../breadcrumb';
import { approvalStale, resolveWorkflow } from '../workflow';
import { forgetUnsaved, useUnsaved } from '../unsaved';
import { goLink } from '../route';
import { confirmAction } from '../kit';

// Domain colours matching the JSX viewer
const DOMAIN_COLOURS = {
  need: '#64748b', sensing: '#0ea5e9', comms: '#a855f7', power: '#f59e0b',
  mechanical: '#f97316', thermal: '#fb7185', industrial: '#e879f9',
  security: '#e11d48', safety: '#fcd34d', compliance: '#64748b',
  ux: '#10b981', manufacture: '#84cc16', identity: '#06b6d4',
  firmware: '#8b5cf6', data: '#f472b6', cost: '#34d399', system: '#94a3b8',
};

function DomainBadge({ domain, style = {} }) {
  if (!domain) return null;
  const colour = DOMAIN_COLOURS[domain] || '#94a3b8';
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 4,
      padding: '2px 8px', borderRadius: 4, fontSize: 12, fontWeight: 600,
      background: colour + '22', color: 'var(--nt-text)',
      border: `1px solid ${colour}55`,
      ...style,
    }}>
      <span style={{ width: 6, height: 6, borderRadius: '50%', background: colour, flexShrink: 0 }} />
      {domain}
    </span>
  );
}

function TypeBadge({ reqType, style = {} }) {
  const { state } = useApp();
  if (!reqType) return null;
  const colours = {
    functional: '#1f6feb', performance: '#8957e5', safety: '#f85149',
    security: '#d29922', interface: '#39d353', stakeholder_need: '#64748b',
  };
  const colour = colours[reqType] || '#8b949e';
  return (
    <span style={{
      padding: '2px 7px', borderRadius: 4, fontSize: 12,
      background: colour + '22', color: 'var(--nt-text)',
      border: `1px solid ${colour}88`,
      ...style,
    }}>{labelOf.type(reqType, state.hierarchy)}</span>
  );
}

// ---------------------------------------------------------------------------
function MarkdownEditor({ value, onChange, rows = 5, 'aria-label': label }) {
  const { state } = useApp();
  const isDark = state.theme !== 'light';
  const [preview, setPreview] = useState(false);
  const [renderedHtml, setRenderedHtml] = useState('');

  // Render via server when switching to preview
  useEffect(() => {
    if (!preview || !value) { setRenderedHtml(''); return; }
    api.render.markdown(value)
      .then(r => setRenderedHtml(r.html))
      .catch(() => setRenderedHtml(renderMarkdown(value))); // fallback
  }, [preview, value]);

  return (
    <div className="md-editor">
      <div className="md-editor-toolbar">
        <button className={`md-tab ${!preview ? 'active' : ''}`} onClick={() => setPreview(false)}>Edit</button>
        <button className={`md-tab ${preview ? 'active' : ''}`} onClick={() => setPreview(true)}>Preview</button>
      </div>
      {preview ? (
        <div className="md-preview" dangerouslySetInnerHTML={{ __html: safeHtml(renderedHtml || renderMarkdown(value || '')) }} />
      ) : (
        <Suspense fallback={
          <textarea
            className="nt-textarea md-codemirror md-textarea-fallback"
            value={value || ''}
            rows={rows}
            aria-label={label}
            onChange={e => onChange && onChange(e.target.value)}
            spellCheck={false}
          />
        }>
          <CodeMirrorEditor
            value={value || ''}
            height={`${rows * 22}px`}
            theme={isDark ? oneDark : oneLight}
            extensions={[markdown(), EditorView.lineWrapping, EditorView.contentAttributes.of(label ? { 'aria-label': label } : {})]}
            onChange={onChange}
            basicSetup={{ lineNumbers: false, foldGutter: false, highlightActiveLine: true }}
            className="md-codemirror"
          />
        </Suspense>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Decisions named in a requirement's text ([DEC-012], or an old [TBD-002] through its alias), shown as chips,
// and the "Decision accepted: check the wording" note (Q007). The text is only changed when someone asks (#371).
// ---------------------------------------------------------------------------
const MARKER = /\[((?:DEC|TBD)-[A-Za-z0-9_-]+)\]/g;

function DecisionMarkers({ draft, uid, dirty, onInsert, onChecked }) {
  const { toast } = useApp();
  const [decisions, setDecisions] = useState([]);
  const [notes, setNotes] = useState([]);
  const text = draft.content?.description || '';
  const keys = [...new Set([...text.matchAll(MARKER)].map(m => m[1]))];

  useEffect(() => { api.decisions.list().then(setDecisions).catch(() => {}); }, []);
  useEffect(() => {
    api.requirements.quality(uid).then(r => setNotes((r.findings || []).filter(f => f.code === 'Q007')))
      .catch(() => setNotes([]));
  }, [uid, draft.last_modified, draft.decision_wording_checked?.length]);

  const find = key => decisions.find(d => d.id === key || (d.aliases || []).includes(key));
  if (!keys.length && !notes.length) return null;

  const insert = note => {
    const d = decisions.find(x => x.uid === note.decision);
    const marker = keys.find(k => find(k)?.uid === note.decision);
    const addition = note.decision_text.trim();
    onInsert(marker ? text.replace(`[${marker}]`, `${addition} [${marker}]`) : `${text.trim()} ${addition} [${d?.id || note.decision_id}]`);
  };
  const fine = async note => {
    try { onChecked(await api.decisions.wordingFine(uid, note.decision)); setNotes(n => n.filter(x => x !== note)); }
    catch (err) { toast(err.message, 'error'); }
  };

  return (
    <div className="decision-markers" data-testid="decision-markers">
      {keys.length > 0 && (
        <div className="decision-chips">
          <span className="field-label">Decisions named here</span>
          {keys.map(key => {
            const d = find(key);
            const state = !d ? 'unknown' : isPendingDecision(d) ? 'pending' : d.status;
            const title = !d ? `${key} is not a known decision`
              : isPendingDecision(d) ? `${d.id} is pending: ${d.title}` : `${d.id} ${decisionStatusLabel(d.status)}: ${d.content?.resolution || d.title}`;
            return <span key={key} className={`decision-chip decision-chip--${state}`} title={title}>
              {state === 'accepted' && <span aria-hidden="true">✓ </span>}{d?.id || key}
              <span className="sr-only"> ({d ? decisionStatusLabel(d.status) : 'unknown'})</span></span>;
          })}
        </div>
      )}
      {notes.map(note => (
        <div key={note.decision} className="decision-note" role="status">
          <div className="decision-note-text"><strong>Decision accepted: check the wording.</strong>{' '}
            {note.decision_id} was accepted: {note.decision_text || 'see the decision'}.</div>
          <button className="nt-btn" onClick={() => insert(note)}>Insert decision text</button>
          <button className="nt-btn nt-btn-ghost" onClick={() => fine(note)} disabled={dirty}
            title={dirty ? 'Save your changes first' : 'Record that the wording still fits'}>Wording is fine</button>
        </div>
      ))}
    </div>
  );
}

// Minimal Markdown renderer (no dep, handles basic inline + code blocks)
function renderMarkdown(text) {
  let html = text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/```[\s\S]*?```/g, m => `<pre><code>${m.slice(3, -3)}</code></pre>`)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
    .replace(/^#{1,3} (.+)$/gm, (_, t) => `<strong>${t}</strong>`)
    .replace(/\n/g, '<br/>');
  return html;
}

// ---------------------------------------------------------------------------
// Controlled list editor -- picks from enum vocabulary, flags unknowns
// ---------------------------------------------------------------------------
function ControlledListEditor({ items = [], onChange, vocabulary = [], placeholder = 'Select or type...', allowFreeText = false, 'aria-label': label }) {
  const [inputVal, setInputVal] = useState('');
  const [showDropdown, setShowDropdown] = useState(false);

  const filtered = vocabulary.filter(v => 
    !items.includes(v) && v.toLowerCase().includes(inputVal.toLowerCase())
  );

  const add = (val) => {
    const v = val.trim();
    if (!v || items.includes(v)) return;
    onChange([...items, v]);
    setInputVal('');
    setShowDropdown(false);
  };

  const remove = (val) => onChange(items.filter(i => i !== val));

  return (
    <div className="controlled-list">
      <div className="controlled-list-chips">
        {items.map(item => {
          const known = vocabulary.length === 0 || vocabulary.includes(item);
          return (
            <span key={item} className={`chip ${known ? '' : 'chip--unknown'}`} title={known ? '' : 'Not in vocabulary -- add it in Vocabularies'}>
              {item}
              {!known && <span className="chip-warn">⚠</span>}
              <button className="chip-remove" aria-label={`Remove ${item}`} onClick={() => remove(item)}>✕</button>
            </span>
          );
        })}
      </div>
      <div className="controlled-list-input" style={{ position: 'relative' }}>
        <input className="nt-input" aria-label={label || placeholder}
          value={inputVal}
          onChange={e => { setInputVal(e.target.value); setShowDropdown(true); }}
          onFocus={() => setShowDropdown(true)}
          onBlur={() => setTimeout(() => setShowDropdown(false), 150)}
          onKeyDown={e => {
            if (e.key === 'Enter') { e.preventDefault(); if (filtered[0]) add(filtered[0]); else if (allowFreeText) add(inputVal); }
            if (e.key === 'Escape') setShowDropdown(false);
          }}
          placeholder={placeholder}
        />
        {showDropdown && (filtered.length > 0 || (allowFreeText && inputVal.trim())) && (
          <div className="controlled-list-dropdown">
            {filtered.map(v => (
              <div key={v} className="controlled-list-option" onMouseDown={() => add(v)}>
                {v}
              </div>
            ))}
            {allowFreeText && inputVal.trim() && !vocabulary.includes(inputVal.trim()) && (
              <div className="controlled-list-option controlled-list-option--new" onMouseDown={() => add(inputVal.trim())}>
                <span style={{ color: 'var(--nt-subtle-text)', fontSize: 12, marginRight: 4 }}>NEW</span>
                {inputVal.trim()}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// String list editor (free-text -- for constraints, assumptions, reviewers)
// ---------------------------------------------------------------------------
function Field({ label, children, hint, help }) {
  // Help for the core fields (#396): the ? next to the label explains the field.
  return (
    <div className="field-group">
      <label className="field-label">{label}{hint && <span className="field-hint">{hint}</span>}
        {help ? <FieldHelp field={label} text={help} /> : typeof label === 'string' && <FieldHelp field={label} />}</label>
      {named(children, label)}
    </div>
  );
}

/** Give the one control in a field the field's label as its accessible name (#449). */
function named(child, label) {
  if (!isValidElement(child) || typeof label !== 'string' || child.props['aria-label']) return child;
  const control = typeof child.type !== 'string' || ['input', 'select', 'textarea'].includes(child.type);
  return control ? cloneElement(child, { 'aria-label': label }) : child;
}

/** The statuses of the item's own workflow (#438). A move the workflow does not allow now is listed but disabled. */
function StatusSelect({ wf, saved, value, options = [], onChange, 'aria-label': label }) {
  if (!wf) return <EnumSelect aria-label={label} value={value} options={options} onChange={onChange} nullable={false} />;
  const allowed = wf.transitions[saved] || [];
  const from = wf.states.find(s => s.id === saved)?.label || labelOf.plain(saved);
  const next = movesInWords(wf, saved);
  return (
    <>
      <select className="nt-select" aria-label={label} value={value ?? ''} onChange={e => onChange(e.target.value)}>
        {!wf.states.some(s => s.id === value) && <option value={value ?? ''}>{labelOf.plain(value)} (not a status of this type)</option>}
        {wf.states.map(s => {
          const ok = s.id === saved || allowed.includes(s.id) || !wf.states.some(x => x.id === saved);
          return <option key={s.id} value={s.id} disabled={!ok}>{s.label || labelOf.plain(s.id)}{ok ? '' : ` (not from ${from})`}</option>;
        })}
      </select>
      <div className="text-muted" style={{ fontSize: 12 }}>{next ? `From ${from} it can move to ${next}.` : `${from} is a final status.`}</div>
    </>
  );
}

function EnumSelect({ value, options = [], onChange, nullable = true, 'aria-label': label }) {
  return (
    <select className="nt-select" aria-label={label} value={value ?? ''} onChange={e => onChange(e.target.value || null)}>
      {nullable && <option value="">—</option>}
      {options.map(o => <option key={o} value={o}>{labelOf.plain(o)}</option>)}
    </select>
  );
}

function StringListEditor({ items = [], onChange, placeholder = 'Add item...', 'aria-label': label }) {
  const [draft, setDraft] = useState('');
  const add = () => {
    const t = draft.trim();
    if (t && !items.includes(t)) { onChange([...items, t]); setDraft(''); }
  };
  return (
    <div className="string-list">
      <div className="string-list-items">
        {items.map((item, i) => (
          <div key={i} className="string-list-item">
            <span>{item}</span>
            <button className="string-list-remove" aria-label={`Remove ${item}`} onClick={() => onChange(items.filter((_, j) => j !== i))}>✕</button>
          </div>
        ))}
      </div>
      <div className="string-list-add">
        <input className="nt-input" aria-label={label || placeholder} value={draft} onChange={e => setDraft(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} placeholder={placeholder} />
        <button className="nt-btn" onClick={add}>Add</button>
      </div>
    </div>
  );
}

function Section({ title, children, defaultOpen = true, static: isStatic = false }) {
  const [open, setOpen] = useState(defaultOpen);
  if (isStatic) return (
    <div className="editor-section">
      <div className="editor-section-header editor-section-header--static">
        <span className="editor-section-title">{title}</span>
      </div>
      <div className="editor-section-body">{children}</div>
    </div>
  );
  return (
    <div className="editor-section">
      <div className="editor-section-header" onClick={() => setOpen(o => !o)}>
        <span className="editor-section-toggle">{open ? '▾' : '▸'}</span>
        <span className="editor-section-title">{title}</span>
      </div>
      {open && <div className="editor-section-body">{children}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// AC links sub-editor
// ---------------------------------------------------------------------------
function ACLinksEditor({ links = [], onChange, enums }) {
  const [form, setForm] = useState({ system: 'test_management', type: 'test_case', ref: '', title: '' });
  const add = () => {
    if (!form.ref.trim()) return;
    onChange([...links, { ...form }]);
    setForm({ system: 'test_management', type: 'test_case', ref: '', title: '' });
  };
  const remove = (i) => onChange(links.filter((_, j) => j !== i));
  const linkSystems = enums?.link_system || ['test_management', 'jira', 'github', 'gitlab', 'sharepoint', 'other'];
  const linkTypes = enums?.link_type || ['test_case', 'test_suite', 'defect', 'backlog_item', 'review', 'other'];
  return (
    <div className="ac-links-editor">
      {links.map((link, i) => (
        <div key={i} className="ac-link-row">
          <span className="badge" style={{ fontSize: 12 }}>{link.system}</span>
          <span className="badge" style={{ background: 'var(--nt-accent-soft)', color: 'var(--nt-accent)', fontSize: 12 }}>{link.type}</span>
          <span className="mono" style={{ fontSize: 12, color: 'var(--nt-muted)' }}>{link.ref}</span>
          {link.title && <span style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>{link.title}</span>}
          <button className="string-list-remove" aria-label={`Remove link ${link.ref}`} onClick={() => remove(i)}>✕</button>
        </div>
      ))}
      <div className="ac-links-add">
        <select className="nt-select" aria-label="Link system" value={form.system} onChange={e => setForm(f => ({ ...f, system: e.target.value }))} style={{ flex: '0 0 130px' }}>
          {linkSystems.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <select className="nt-select" aria-label="Link type" value={form.type} onChange={e => setForm(f => ({ ...f, type: e.target.value }))} style={{ flex: '0 0 110px' }}>
          {linkTypes.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
        <input className="nt-input" value={form.ref} onChange={e => setForm(f => ({ ...f, ref: e.target.value }))} placeholder="ref" style={{ flex: 1 }} />
        <input className="nt-input" value={form.title} onChange={e => setForm(f => ({ ...f, title: e.target.value }))} placeholder="title (opt)" style={{ flex: 1 }} />
        <button className="nt-btn" onClick={add} style={{ height: 28, whiteSpace: 'nowrap', flexShrink: 0 }}>Add</button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Acceptance Criteria editor
// ---------------------------------------------------------------------------
// Suggested criteria (#393): shown for the person to accept one by one; nothing is added until they do.
function SuggestAc({ title, description, reqType, onAccept }) {
  const { toast } = useApp();
  const [items, setItems] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = async () => {
    setBusy(true);
    try {
      const r = await api.analysis.generateAc(title, description, reqType);
      setItems((r.scenarios || []).map(s => ({ key: s.id, text: s.text || `Given ${s.given}\nWhen ${s.when}\nThen ${s.then}` })));
    } catch (err) { toast(err.message, 'error'); }
    finally { setBusy(false); }
  };
  if (!items) return (
    <button type="button" className="nt-btn nt-btn-ghost" onClick={load} disabled={busy || !title}>
      {busy ? <span className="nt-spinner" /> : '✨ Suggest acceptance criteria'}</button>
  );
  return (
    <div className="suggest-box" role="region" aria-label="Suggested acceptance criteria">
      <div className="field-label" style={{ display: 'flex', alignItems: 'center' }}>
        <span className="grow">Suggestions: accept the ones that fit, then edit them</span>
        <button type="button" className="nt-btn nt-btn-ghost" onClick={() => setItems(null)}>Close</button>
      </div>
      {items.length === 0 && <div className="text-muted" style={{ fontSize: 12 }}>No more suggestions.</div>}
      {items.map(it => (
        <div key={it.key} className="suggest-item">
          <pre className="suggest-text">{it.text}</pre>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="nt-btn"
              onClick={() => { onAccept(it.text); setItems(l => l.filter(x => x.key !== it.key)); }}>Accept</button>
            <button type="button" className="nt-btn nt-btn-ghost"
              onClick={() => setItems(l => l.filter(x => x.key !== it.key))}>Dismiss</button>
          </div>
        </div>
      ))}
    </div>
  );
}

// Suggested test cases (#393): accepting one links it to its criterion as a test_case, so verification by test
// has its test reference; nothing changes until the person accepts.
function SuggestTests({ uid, dirty, acs, onChange }) {
  const { toast } = useApp();
  const [items, setItems] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = async () => {
    setBusy(true);
    try {
      const r = await api.analysis.generateTests(uid);
      setItems(r.test_cases || []);
    } catch (err) { toast(err.message, 'error'); }
    finally { setBusy(false); }
  };
  const accept = (tc) => {
    const link = { system: 'test_management', type: 'test_case', ref: tc.test_id, title: tc.title };
    const acRef = tc.test_id.startsWith('TEST-AC-') ? tc.test_id.slice('TEST-AC-'.length) : null;
    let idx = acRef ? acs.findIndex(ac => String(ac.id) === acRef) : -1;
    if (idx < 0 && acs.length) idx = 0;
    if (idx < 0) {
      onChange([...acs, { uid: `new-${Date.now()}`, id: `AC-${Date.now()}`, text: tc.expected_result || tc.title, links: [link] }]);
    } else {
      onChange(acs.map((ac, i) => i === idx ? { ...ac, links: [...(ac.links || []), link] } : ac));
    }
    setItems(l => l.filter(x => x.test_id !== tc.test_id));
  };
  if (!items) return (
    <button type="button" className="nt-btn nt-btn-ghost" onClick={load} disabled={busy || dirty}
      title={dirty ? 'Save first: suggestions are made from the saved item' : 'Suggest test cases from the acceptance criteria'}>
      {busy ? <span className="nt-spinner" /> : '✨ Suggest test cases'}</button>
  );
  return (
    <div className="suggest-box" role="region" aria-label="Suggested test cases">
      <div className="field-label" style={{ display: 'flex', alignItems: 'center' }}>
        <span className="grow">Suggested test cases: accepting one links it to its acceptance criterion</span>
        <button type="button" className="nt-btn nt-btn-ghost" onClick={() => setItems(null)}>Close</button>
      </div>
      {items.length === 0 && <div className="text-muted" style={{ fontSize: 12 }}>No more suggestions.</div>}
      {items.map(tc => (
        <div key={tc.test_id} className="suggest-item">
          <div><span className="mono" style={{ fontSize: 12 }}>{tc.test_id}</span> {tc.title}</div>
          <pre className="suggest-text">{(tc.test_steps || []).join('\n')}{tc.expected_result ? `\nExpected: ${tc.expected_result}` : ''}</pre>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="nt-btn" onClick={() => accept(tc)}>Accept</button>
            <button type="button" className="nt-btn nt-btn-ghost"
              onClick={() => setItems(l => l.filter(x => x.test_id !== tc.test_id))}>Dismiss</button>
          </div>
        </div>
      ))}
    </div>
  );
}

function ACEditor({ acs = [], onChange, enums, suggest }) {
  const [draftText, setDraftText] = useState('');
  const addAc = () => {
    const text = draftText.trim();
    if (!text) return;
    onChange([...acs, { uid: `new-${Date.now()}`, id: `AC-${Date.now()}`, text, links: [] }]);
    setDraftText('');
  };
  const updateText = (idx, text) => onChange(acs.map((ac, i) => i === idx ? { ...ac, text } : ac));
  const updateLinks = (idx, links) => onChange(acs.map((ac, i) => i === idx ? { ...ac, links } : ac));
  const [expandedAc, setExpandedAc] = useState(null);
  const remove = (idx) => onChange(acs.filter((_, i) => i !== idx));
  return (
    <div className="ac-editor">
      {acs.map((ac, idx) => (
        <div key={ac.uid} className="ac-item">
          <div className="ac-item-header">
            <span className="ac-id mono">{ac.id}</span>
            <button
              className="nt-btn nt-btn-ghost"
              onClick={() => setExpandedAc(expandedAc === idx ? null : idx)}
              title="Edit links for this criterion"
            >
              {(ac.links?.length || 0) > 0 ? `${ac.links.length} link(s)` : '+ links'}
            </button>
            <button className="ac-remove" aria-label={`Remove ${ac.id}`} onClick={() => remove(idx)}>✕</button>
          </div>
          <textarea className="nt-textarea" aria-label={`Acceptance criterion ${ac.id}`} value={ac.text || ''} rows={3} onChange={e => updateText(idx, e.target.value)} />
          {expandedAc === idx && (
            <div className="ac-links-wrap">
              <ACLinksEditor links={ac.links || []} onChange={links => updateLinks(idx, links)} enums={enums} />
            </div>
          )}
        </div>
      ))}
      <div className="ac-add">
        <textarea className="nt-textarea" aria-label="New acceptance criterion" value={draftText} onChange={e => setDraftText(e.target.value)} rows={2} placeholder="Given... When... Then..." />
        <div style={{ display: 'flex', gap: 8, marginTop: 4, alignItems: 'flex-start', flexWrap: 'wrap' }}>
          <button className="nt-btn" onClick={addAc}>+ Add criterion</button>
          {suggest && <SuggestAc {...suggest}
            onAccept={text => onChange([...acs, { uid: `new-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, id: `AC-${Date.now()}`, text, links: [] }])} />}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Attributes editor (key/value with reserved key autocomplete)
// ---------------------------------------------------------------------------
const RESERVED_ATTRS = [
  'variant_', 'reusable', 'nfr', 'negative', 'status_condition',
  'source', 'source_ref', 'source_document', 'baseline', 'maturity',
];

function AttributesEditor({ attrs = {}, onChange }) {
  const [newKey, setNewKey] = useState('');
  const [newVal, setNewVal] = useState('');

  const set = (key, val) => onChange({ ...attrs, [key]: val });
  const del = (key) => { const n = { ...attrs }; delete n[key]; onChange(n); };
  const add = () => {
    const k = newKey.trim();
    if (!k) return;
    onChange({ ...attrs, [k]: newVal });
    setNewKey(''); setNewVal('');
  };

  return (
    <div className="attrs-editor">
      {Object.entries(attrs).map(([key, val]) => (
        <div key={key} className="attr-row">
          <span className="attr-key mono">{key}</span>
          {typeof val === 'boolean' ? (
            <input type="checkbox" aria-label={key} checked={val} onChange={e => set(key, e.target.checked)} style={{ width: 'auto' }} />
          ) : (
            <input className="nt-input" aria-label={key} value={String(val)} onChange={e => set(key, e.target.value)} style={{ flex: 1 }} />
          )}
          <button className="string-list-remove" aria-label={`Remove ${key}`} onClick={() => del(key)}>✕</button>
        </div>
      ))}
      <div className="attr-add">
        <input className="nt-input"
          value={newKey}
          onChange={e => setNewKey(e.target.value)}
          placeholder="key"
          list="attr-suggestions"
          style={{ flex: 1 }}
        />
        <datalist id="attr-suggestions">
          {RESERVED_ATTRS.map(k => <option key={k} value={k} />)}
        </datalist>
        <input className="nt-input" value={newVal} onChange={e => setNewVal(e.target.value)} placeholder="value" style={{ flex: 1 }} />
        <button className="nt-btn" onClick={add}>Add</button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// NFR editor (numeric key/value)
// ---------------------------------------------------------------------------
function NfrEditor({ nfr = {}, nfrKeys = [], onChange }) {
  const [newKey, setNewKey] = useState('');
  const [newVal, setNewVal] = useState('');

  const set = (key, val) => {
    const n = parseFloat(val);
    onChange({ ...nfr, [key]: isNaN(n) ? val : n });
  };
  const del = (key) => { const n = { ...nfr }; delete n[key]; onChange(n); };
  const add = () => {
    const k = newKey.trim();
    if (!k) return;
    const n = parseFloat(newVal);
    onChange({ ...nfr, [k]: isNaN(n) ? newVal : n });
    setNewKey(''); setNewVal('');
  };

  return (
    <div className="attrs-editor">
      {Object.entries(nfr).map(([key, val]) => (
        <div key={key} className="attr-row">
          <span className={`attr-key mono ${nfrKeys.length && !nfrKeys.includes(key) ? 'attr-key-warn' : ''}`} title={nfrKeys.length && !nfrKeys.includes(key) ? 'Key not in enums.yaml nfr_keys' : ''}>
            {key}{nfrKeys.length && !nfrKeys.includes(key) ? ' ⚠' : ''}
          </span>
          <input className="nt-input" type="number" aria-label={key} value={val} onChange={e => set(key, e.target.value)} style={{ flex: 1 }} />
          <button className="string-list-remove" aria-label={`Remove ${key}`} onClick={() => del(key)}>✕</button>
        </div>
      ))}
      <div className="attr-add">
        <input className="nt-input" value={newKey} onChange={e => setNewKey(e.target.value)} placeholder="key (e.g. latency_ms)" list="nfr-keys-list" style={{ flex: 1 }} />
        <datalist id="nfr-keys-list">{nfrKeys.map(k => <option key={k} value={k} />)}</datalist>
        <input className="nt-input" type="number" value={newVal} onChange={e => setNewVal(e.target.value)} placeholder="value" style={{ flex: 1 }} />
        <button className="nt-btn" onClick={add}>Add</button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Relationships editor
// ---------------------------------------------------------------------------
export function RelationshipsEditor({ rels = [], onChange, enums, excludeUid, onClearSuspect }) {
  const { dispatch } = useApp();
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [newType, setNewType] = useState('derived_from');
  const searchRef = useRef(null);

  const doSearch = useCallback(async (q) => {
    if (!q.trim()) { setResults([]); return; }
    try {
      const r = await api.search(q);
      setResults(r.filter(x => x.uid !== excludeUid));
    } catch { setResults([]); }
  }, [excludeUid]);

  useEffect(() => {
    const t = setTimeout(() => doSearch(search), 250);
    return () => clearTimeout(t);
  }, [search, doSearch]);

  const addRel = (targetUid, targetId, targetTitle) => {
    if (rels.some(r => r.target?.uid === targetUid && r.type === newType)) return;
    onChange([...rels, { type: newType, target: { uid: targetUid }, _display: `${targetId} — ${targetTitle}` }]);
    setSearch(''); setResults([]);
  };

  const remove = (idx) => onChange(rels.filter((_, i) => i !== idx));

  const navigateTo = (rel) => {
    const uid = rel.target?.uid;
    if (uid && !uid.startsWith('__')) {
      dispatch({ type: 'SELECT', uid, artefactType: 'requirement' });
    }
  };

  return (
    <div className="rels-editor">
      {rels.map((rel, idx) => (
        <div key={idx} className="rel-row">
          <span className="rel-type badge" title={rel.type}>{labelOf.link(rel.type)}</span>
          {rel.suspect && (
            <span className="rel-suspect badge" title="The linked item changed after this link was made">⚠ suspect</span>
          )}
          <button className="rel-target-link" title="Open this item" onClick={() => navigateTo(rel)}>
            {rel._display || rel.target?.uid?.slice(0, 12) + '...'}
          </button>
          {rel.suspect && (
            <>
              <button className="rel-suspect-btn" title="Open the linked item to review the change" onClick={() => navigateTo(rel)}>Review</button>
              {onClearSuspect && (
                <button className="rel-suspect-btn" title="Mark this link as reviewed" onClick={() => onClearSuspect(rel)}>Clear suspect</button>
              )}
            </>
          )}
          <button className="string-list-remove" aria-label={`Remove link to ${rel._display || rel.target?.uid}`} onClick={() => remove(idx)}>✕</button>
        </div>
      ))}
      <div className="rel-add">
        <select className="nt-select" aria-label="Link type" value={newType} onChange={e => setNewType(e.target.value)} style={{ flex: '0 0 160px' }}>
          {(enums?.relationship_type || []).map(t => <option key={t} value={t}>{labelOf.link(t)}</option>)}
        </select>
        <div className="rel-search-wrap">
          <input className="nt-input"
            ref={searchRef}
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by ID or title..."
          />
          {results.length > 0 && (
            <div className="rel-dropdown">
              {results.map(r => (
                <div key={r.uid} className="rel-option" onClick={() => addRel(r.uid, r.id, r.title)}>
                  <span className="mono" style={{ fontSize: 12 }}>{r.id}</span>
                  <span style={{ color: 'var(--nt-muted)', marginLeft: 6 }}>{r.title}</span>
                  <span className="badge" style={{ marginLeft: 6, fontSize: 12 }}>{r.type}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Links editor (external references) with tool presets
// ---------------------------------------------------------------------------
const LINK_PRESETS = [
  { system: 'jira',   type: 'backlog_item', label: 'Jira',    placeholder: 'PROJECT-123' },
  { system: 'ado',    type: 'work_item',    label: 'ADO',     placeholder: 'AB#12345' },
  { system: 'github', type: 'issue',        label: 'GitHub',  placeholder: 'owner/repo#123' },
  { system: 'github', type: 'pull_request', label: 'PR',      placeholder: 'owner/repo#456' },
  { system: 'gitlab', type: 'issue',        label: 'GitLab',  placeholder: 'group/repo#78' },
  { system: 'git',    type: 'commit',       label: 'Commit',  placeholder: 'abc1234' },
  { system: 'git',    type: 'tag',          label: 'Git tag', placeholder: 'v1.2.3' },
];

function LinksEditor({ links = [], onChange, enums }) {
  const [form, setForm] = useState({ system: 'jira', type: 'backlog_item', ref: '', title: '', system_name: '' });
  const [showFull, setShowFull] = useState(false);

  const addLink = (system, type, ref, title = '') => {
    if (!ref.trim()) return;
    onChange([...links, { system, type, ref, title, ref_type: 'id', system_name: '' }]);
  };

  const addFromForm = () => {
    if (!form.ref.trim()) return;
    onChange([...links, { ...form }]);
    setForm({ system: 'jira', type: 'backlog_item', ref: '', title: '', system_name: '' });
    setShowFull(false);
  };

  const remove = (idx) => onChange(links.filter((_, i) => i !== idx));

  const SYSTEM_ICONS = { jira: '◉', ado: '◈', github: '◎', gitlab: '◉', git: '⑂', other: '⊞' };

  return (
    <div className="links-editor">
      {links.map((link, idx) => (
        <div key={idx} className="link-row">
          <span className="link-system-icon">{SYSTEM_ICONS[link.system] || '⊞'}</span>
          <span className="badge" style={{ fontSize: 12 }}>{link.system}</span>
          <span className="badge" style={{ background: 'var(--nt-accent-soft)', color: 'var(--nt-accent)', fontSize: 12 }}>{link.type}</span>
          {link.ref.startsWith('http') ? (
            <a href={link.ref} target="_blank" rel="noopener noreferrer" className="link-ref mono">{link.title || link.ref}</a>
          ) : (
            <span className="link-ref mono">{link.ref}</span>
          )}
          {link.title && !link.ref.startsWith('http') && <span className="link-title">{link.title}</span>}
          <button className="string-list-remove" aria-label={`Remove link ${link.ref}`} onClick={() => remove(idx)}>✕</button>
        </div>
      ))}

      {/* Quick-add preset buttons */}
      <div className="link-presets">
        {LINK_PRESETS.map((p, i) => (
          <QuickLinkButton key={i} preset={p} onAdd={addLink} />
        ))}
        <button
          className={`link-preset-btn ${showFull ? 'active' : ''}`}
          onClick={() => setShowFull(v => !v)}
          title="Custom link"
        >+ Custom</button>
      </div>

      {showFull && (
        <div className="link-form">
          <select className="nt-select" aria-label="Link system" value={form.system} onChange={e => setForm(f => ({ ...f, system: e.target.value }))} style={{ flex: '0 0 110px' }}>
            {(enums?.link_system || ['jira','ado','github','gitlab','git','sharepoint','confluence','other']).map(s => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <select className="nt-select" aria-label="Link type" value={form.type} onChange={e => setForm(f => ({ ...f, type: e.target.value }))} style={{ flex: '0 0 120px' }}>
            {(enums?.link_type || ['backlog_item','work_item','issue','pull_request','commit','tag','defect','test_case','review','document','other']).map(t => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <input className="nt-input" value={form.ref} onChange={e => setForm(f => ({ ...f, ref: e.target.value }))} placeholder="ref, ID, or URL" style={{ flex: 1 }} />
          <input className="nt-input" value={form.title} onChange={e => setForm(f => ({ ...f, title: e.target.value }))} placeholder="title (optional)" style={{ flex: 1 }} />
          <button className="nt-btn nt-btn-primary" style={{ height: 28, whiteSpace: 'nowrap', flexShrink: 0 }} onClick={addFromForm}>Add</button>
        </div>
      )}
    </div>
  );
}

function QuickLinkButton({ preset, onAdd }) {
  const [ref, setRef] = useState('');
  const [active, setActive] = useState(false);
  if (!active) {
    return (
      <button className="link-preset-btn" onClick={() => setActive(true)} title={`Add ${preset.label} link`}>
        + {preset.label}
      </button>
    );
  }
  return (
    <div className="link-quick-input">
      <span className="link-preset-label">{preset.label}</span>
      <input className="nt-input"
        autoFocus
        value={ref}
        onChange={e => setRef(e.target.value)}
        placeholder={preset.placeholder}
        onKeyDown={e => {
          if (e.key === 'Enter') { onAdd(preset.system, preset.type, ref); setRef(''); setActive(false); }
          if (e.key === 'Escape') { setActive(false); setRef(''); }
        }}
        style={{ width: 130, height: 26, fontSize: 12 }}
      />
      <button className="nt-btn nt-btn-primary" style={{ height: 26 }}
        onClick={() => { onAdd(preset.system, preset.type, ref); setRef(''); setActive(false); }}>
        Add
      </button>
      <button className="nt-btn nt-btn-ghost" style={{ height: 26 }} onClick={() => { setActive(false); setRef(''); }}>✕</button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Parent picker (search-based replacement for parentId text input)
// ---------------------------------------------------------------------------
function ParentPicker({ value, onChange, excludeUid, 'aria-label': name }) {
  const [search, setSearch] = useState('');
  const [results, setResults] = useState([]);
  const [label, setLabel] = useState('');

  // Resolve existing parentId to a label
  useEffect(() => {
    if (!value) { setLabel(''); return; }
    api.requirements.get(value)
      .then(r => setLabel(`${r.id} — ${r.title}`))
      .catch(() => setLabel(value.slice(0, 12) + '...'));
  }, [value]);

  useEffect(() => {
    if (!search.trim()) { setResults([]); return; }
    const t = setTimeout(() => {
      api.search(search).then(r => setResults(r.filter(x => x.uid !== excludeUid && x.type === 'requirement')));
    }, 250);
    return () => clearTimeout(t);
  }, [search, excludeUid]);

  const select = (uid, id, title) => {
    onChange(uid);
    setLabel(`${id} — ${title}`);
    setSearch(''); setResults([]);
  };

  const clear = () => { onChange(null); setLabel(''); setSearch(''); };

  return (
    <div className="parent-picker">
      {value ? (
        <div className="parent-picker-value">
          <span className="mono" style={{ fontSize: 12, color: 'var(--nt-muted)', flex: 1 }}>{label || value}</span>
          <button className="string-list-remove" onClick={clear} title="Remove parent" aria-label="Remove parent">✕</button>
        </div>
      ) : (
        <div className="rel-search-wrap">
          <input className="nt-input" aria-label={name}
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by ID or title..."
          />
          {results.length > 0 && (
            <div className="rel-dropdown">
              {results.map(r => (
                <div key={r.uid} className="rel-option" onClick={() => select(r.uid, r.id, r.title)}>
                  <span className="mono" style={{ fontSize: 12 }}>{r.id}</span>
                  <span style={{ color: 'var(--nt-muted)', marginLeft: 6, fontSize: 12 }}>{r.title}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Inline validation summary
// ---------------------------------------------------------------------------
// Which editor tab holds a finding's field, so a finding can take you to it (#386).
const TEMPLATE_FIELDS = ['req_type', 'priority', 'domain', 'discipline', 'verification_method', 'safety_related',
  'safety_classification', 'risk', 'tags', 'attributes', 'custom_fields', 'nfr', 'constraints', 'assumptions'];

/** The parts of an item worth reusing as a template: its type and text, not its identity, status or links. */
export function templateFromItem(item, label) {
  const fields = {};
  for (const k of TEMPLATE_FIELDS) {
    const v = item[k];
    if (v === undefined || v === null || (Array.isArray(v) && !v.length) || (typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length)) continue;
    fields[k] = v;
  }
  const c = item.content || {};
  fields.content = { description: c.description || '', rationale: c.rationale || '', extended_description: c.extended_description || '' };
  if (item.acceptance_criteria?.length) {
    fields.acceptance_criteria = item.acceptance_criteria.map((ac, i) => ({ id: `AC-${i + 1}`, text: ac.text || '' }));
  }
  const id = label.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'template';
  return { id, label, description: `Made from ${item.id}`, fields };
}

/** Editor > Save as template (#392): add (or replace) a template built from the item. */
async function saveAsTemplate(item, toast) {
  const label = await askText('Name for the template', { defaultValue: item.title, okLabel: 'Save template' });
  if (!label) return;
  try {
    const tmpl = templateFromItem(item, label);
    const list = await api.templates.list();
    const exists = list.some(t => t.id === tmpl.id);
    if (exists && !await confirmAction({ title: 'Replace the template?', confirm: 'Replace', body: `A template "${tmpl.id}" exists.` })) return;
    await api.templates.save(exists ? list.map(t => (t.id === tmpl.id ? tmpl : t)) : [...list, tmpl]);
    toast(`Saved template "${label}"`, 'success');
  } catch (err) { toast(err.message, 'error'); }
}

export function tabForField(field = '') {
  const f = String(field || '');
  if (!f || f.startsWith('content.') || f === 'title' || f === 'id' || f === 'acceptance_criteria' || f === 'parentId') return 'content';
  if (['owner', 'assignee', 'status', 'priority', 'req_type', 'domain', 'risk', 'component', 'iteration', 'estimate',
    'safety_classification', 'safety_related', 'allocated_to', 'tags', 'feature', 'discipline'].includes(f)) return 'classification';
  if (f.startsWith('nfr') || f.startsWith('relationships') || f.startsWith('links') || f.startsWith('attributes')
    || f.startsWith('custom_fields') || f === 'constraints' || f === 'assumptions') return 'relations';
  if (f.startsWith('approval')) return 'content';
  return 'governance';
}

function ValidationSummary({ issues, typeInfo, onGo }) {
  if (!issues) return null;
  const errors = issues.errors || [];
  const warnings = issues.warnings || [];
  if (!errors.length && !warnings.length) return (
    <div className="inline-val inline-val--pass">✓ No issues</div>
  );
  // Plain words, never a bare code (#386); the technical message stays in the tooltip.
  const row = (f, i, kind) => (
    <div key={`${kind}${i}`} className={`inline-val-item inline-val-item--${kind}`} title={f.message}>
      <span className="inline-val-code">{kind === 'error' ? 'Error' : 'Warning'}</span>
      <span className="grow">{labelOf.finding(f, typeInfo)}</span>
      {onGo && f.field && <button type="button" className="nt-btn nt-btn-ghost"
        onClick={() => onGo(f.field)}>Go to field</button>}
    </div>
  );
  return (
    <div className="inline-val">
      {errors.map((e, i) => row(e, i, 'error'))}
      {warnings.map((w, i) => row(w, i, 'warn'))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Custom fields value editor (reads schema, renders appropriate inputs)
// ---------------------------------------------------------------------------
function StrategicFieldsEditor({ fields, values, onChange }) {
  const set = (key, val) => onChange({ ...values, [key]: val });
  return (
    <div className="strategic-fields">
      {fields.map(f => (
        <Field key={f.key} label={f.label || f.key}>
          {f.type === 'list' ? (
            <StringListEditor items={Array.isArray(values[f.key]) ? values[f.key] : []}
              onChange={v => set(f.key, v)} placeholder={`Add ${(f.label || f.key).toLowerCase()}…`} />
          ) : f.type === 'select' ? (
            <select className="nt-select" aria-label={f.label} value={values[f.key] ?? ''} onChange={e => set(f.key, e.target.value || null)}>
              <option value="">—</option>
              {(f.options || []).map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          ) : (
            <textarea className="nt-textarea" aria-label={f.label} rows={2} value={values[f.key] ?? ''} placeholder={f.description}
              onChange={e => set(f.key, e.target.value || null)} />
          )}
        </Field>
      ))}
    </div>
  );
}

function CustomFieldsValueEditor({ schema, values, onChange }) {
  const set = (key, val) => onChange({ ...values, [key]: val });

  return (
    <div className="attrs-editor">
      {schema.filter(f => f.applies_to?.includes('requirement') !== false).map(field => (
        <div key={field.key} className="attr-row">
          <span className="attr-key mono" title={field.description}>
            {field.label || field.key}
            {field.required && <span style={{ color: 'var(--nt-bad)', marginLeft: 2 }}>*</span>}
          </span>
          {field.type === 'boolean' ? (
            <input type="checkbox" aria-label={field.label || field.key} checked={!!values[field.key]}
              onChange={e => set(field.key, e.target.checked)} style={{ width: 'auto' }} />
          ) : field.type === 'number' ? (
            <input className="nt-input" type="number" aria-label={field.label || field.key} value={values[field.key] ?? ''}
              onChange={e => set(field.key, e.target.value === '' ? null : Number(e.target.value))}
              style={{ flex: 1 }} />
          ) : field.type === 'date' ? (
            <input className="nt-input" type="date" aria-label={field.label || field.key} value={values[field.key]?.slice(0, 10) ?? ''}
              onChange={e => set(field.key, e.target.value || null)} style={{ flex: 1 }} />
          ) : field.type === 'select' ? (
            <select className="nt-select" aria-label={field.label || field.key} value={values[field.key] ?? ''} onChange={e => set(field.key, e.target.value || null)} style={{ flex: 1 }}>
              <option value="">—</option>
              {field.options?.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          ) : field.type === 'multiselect' ? (
            <ControlledListEditor
              items={Array.isArray(values[field.key]) ? values[field.key] : []}
              onChange={v => set(field.key, v)}
              vocabulary={field.options || []}
              placeholder={`Select ${field.label || field.key}...`}
            />
          ) : (
            <input className="nt-input" aria-label={field.label || field.key} value={values[field.key] ?? ''} onChange={e => set(field.key, e.target.value || null)}
              style={{ flex: 1 }} placeholder={field.description} />
          )}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
/** Whether moving to ``option`` needs anything the draft does not yet have (so a pop-up is worth showing). */
export function needsInput(option, draft) {
  const r = option?.requires || {};
  if (option?.problem) return true;
  if ((r.fields || []).some(f => f.path !== 'acceptance_criteria' && !isFilled(getPath(draft, f.path)))) return true;
  if (r.acceptance_criteria && !(draft?.acceptance_criteria || []).length) return true;
  if ((option?.rules?.checks || []).length) return true;
  return (r.open_children || []).length > 0 && r.children_enforce !== 'off';
}

/** On an issue still in triage: open it on Work > Issues, where triage turns it into work or rejects it (#379). */
export function RaiseButton({ item }) {
  const { dispatch } = useApp();
  const can = useCan();
  if (item?.req_type !== 'issue' || !['reported', 'in_triage', 'needs_info'].includes(item.status) || !can('write')) return null;
  return (
    <button className="nt-btn"
      title="Decide what this issue is: a defect, a feature or story, or rejected"
      onClick={() => dispatch({ type: 'NAVIGATE', area: 'work', tab: 'issues', uid: item.uid, artefactType: 'requirement' })}>
      Triage this issue</button>
  );
}

/** The status and where it can move next. ``savedStatus`` is what the server has: a move chosen here is part of the
 * draft until it is saved, and says so. */
export function WorkflowStateWidget({ uid, status, savedStatus = status, reqType, draft, onTransition, onSave, readOnly = false, stale = false }) {
  const { state } = useApp();
  const canRole = useCan();
  const can = (perm) => !readOnly && canRole(perm);
  const [dialog, setDialog] = useState(null);

  const wf = resolveWorkflow(reqType, state.hierarchy, state.workflow);
  if (!wf) return null;
  const { states, transitions } = wf;

  // One click moves the item on. When the move needs data the item lacks, ask for it in a pop-up first.
  const move = async (id) => {
    if (!draft) { onTransition(id); return; }
    let option = null;
    try {
      const listed = await api.requirements.transitions(uid);
      option = (listed.transitions || []).find(t => t.to === id) || null;
    } catch { option = null; }
    if (option && needsInput(option, draft)) setDialog(option);
    else onTransition(id);
  };

  const currentState = states.find(s => s.id === status);
  const unsaved = status !== savedStatus;
  const nextTransitions = (transitions[savedStatus] || [])
    .filter(id => id !== status)
    .map(id => states.find(s => s.id === id))
    .filter(Boolean);

  if (!currentState) return (
    <span className="wf-current-state" style={{ color: 'var(--nt-subtle-text)', borderColor: 'var(--nt-border)', background: 'transparent' }}>
      <span style={{ width: 7, height: 7, borderRadius: '50%', background: 'var(--nt-subtle-text)', flexShrink: 0 }} />
      {labelOf.plain(status) || 'Unknown'}
    </span>
  );

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
      <span
        className="wf-current-state"
        style={{ color: 'var(--nt-text)', borderColor: currentState.colour, background: currentState.colour + '15' }}
        title={unsaved ? 'Chosen, but not saved yet' : 'Current status'}
      >
        <span style={{ width: 7, height: 7, borderRadius: '50%', background: currentState.colour, flexShrink: 0 }} />
        {currentState.label}
      </span>
      {stale && !unsaved && <span className="ins-pill amber" title="The text changed after it was approved. Approve this version again, or undo the change.">Approval out of date</span>}
      {unsaved && (
        <span className="wf-unsaved" role="status">
          Not saved yet (was {states.find(s => s.id === savedStatus)?.label || labelOf.plain(savedStatus)})
          {onSave && can('write') && <button className="nt-btn nt-btn-primary" onClick={onSave}>Save move</button>}
        </span>
      )}
      {can('write') && nextTransitions.length > 0 && (
        <span style={{ fontSize: 12, color: 'var(--nt-subtle-text)', marginRight: 2 }}>Move to:</span>
      )}
      {can('write') && nextTransitions.map(t => (
        <button
          key={t.id}
          className="wf-transition-btn"
          style={{ color: 'var(--nt-text)', borderColor: t.colour, background: t.colour + '12' }}
          onClick={() => move(t.id)}
          title={`Change status to ${t.label}`}
        >{t.label}</button>
      ))}
      {dialog && (
        <TransitionDialog option={dialog} draft={draft}
          onCancel={() => setDialog(null)}
          onApply={(next, save, extras) => { const d = dialog; setDialog(null); onTransition(d.to, next, save, extras); }} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Requirement editor
// ---------------------------------------------------------------------------
function RequirementEditor({ uid }) {
  const { state, dispatch, toast } = useApp();
  const canRole = useCan();
  const { enums } = state;
  const [req, setReq] = useState(null);
  // A requirement kept in a shared module opens read-only: a module changes by versioning the module.
  const fromModule = req?._module || null;
  const can = (perm) => !fromModule && canRole(perm);
  const [draft, setDraft] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [forceBlock, setForceBlock] = useState(null);
  const [suggested, setSuggested] = useState(null);
  const [showCommit, setShowCommit] = useState(false);
  const [history, setHistory] = useState(null);
  const [breadcrumb, setBreadcrumb] = useState([]);
  const [validationIssues, setValidationIssues] = useState(null);
  // The open tab is part of the page address (#372), so a link can open an item on a given tab.
  const EDITOR_TAB_IDS = ['content', 'classification', 'relations', 'governance', 'insight'];
  const routedTab = EDITOR_TAB_IDS.includes(state.editorTab) ? state.editorTab : 'content';
  const [activeTab, setActiveTabState] = useState(routedTab);
  const setActiveTab = (tab) => { setActiveTabState(tab); dispatch({ type: 'SET_EDITOR_TAB', payload: tab === 'content' ? null : tab }); };
  useEffect(() => { if (routedTab !== activeTab) setActiveTabState(routedTab); }, [state.editorTab]);

  // Auto-load history when switching to governance tab
  useEffect(() => {
    if (activeTab === 'governance' && !history && uid) {
      api.requirements.history(uid).then(setHistory).catch(() => {});
    }
  }, [activeTab, uid]);

  const loadItem = useCallback((quiet = false) => {
    if (!quiet) setLoading(true);
    return api.requirements.get(uid, state.activeProduct?.id)
      .then(data => {
        setReq(data); setDraft(data);
        // Build breadcrumb by walking parentId chain
        buildBreadcrumb(data.parentId, api.requirements.get, data.uid).then(setBreadcrumb);
      })
      .catch(err => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  }, [uid, state.activeProduct?.id]);

  useEffect(() => { loadItem(); }, [loadItem]);

  // Something else changed this item (the tree moved it): show the server's copy, so a later save cannot undo it.
  useEffect(() => {
    const changed = (e) => { if (e.detail?.uid === uid) loadItem(true); };
    window.addEventListener('groma:item-changed', changed);
    return () => window.removeEventListener('groma:item-changed', changed);
  }, [uid, loadItem]);

  const clearSuspect = async (rel) => {
    const sameLink = r => r.type === rel.type && r.target?.uid === rel.target?.uid;
    const idx = (req?.relationships ?? []).findIndex(sameLink);
    if (idx < 0) { toast('Save the relationship before clearing its suspect flag', 'error'); return; }
    try {
      await api.requirements.clearSuspect(uid, idx);
      const unflag = x => ({ ...x, relationships: (x.relationships ?? []).map(r => sameLink(r) ? { ...r, suspect: false } : r) });
      setReq(unflag); setDraft(unflag);
      window.dispatchEvent(new Event('groma:tree-changed'));
    } catch (err) { toast(err.message, 'error'); }
  };

  const isDirty = JSON.stringify(draft) !== JSON.stringify(req);
  useUnsaved(uid, isDirty, { label: draft?.id, save: () => handleSave(), discard: () => setDraft(req) });

  // Ctrl+S save shortcut
  useEffect(() => {
    const handler = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault();
        if (isDirty && !saving) handleSave();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [isDirty, saving, draft]);

  const patch = useCallback((field, value) => setDraft(d => ({ ...d, [field]: value })), []);
  const patchContent = useCallback((field, value) => setDraft(d => ({ ...d, content: { ...d.content, [field]: value } })), []);
  const patchBlock = useCallback((block, field, value) => setDraft(d => ({ ...d, [block]: { ...d[block], [field]: value } })), []);

  // ``next`` lets the transition pop-up save its own changes at once instead of waiting for the draft state.
  const handleSave = async (next, extras) => {
    const toSave = next && next.uid ? next : draft;
    setSaving(true);
    try {
      // Show what the edit would affect before it is written (FEAT-03).
      const changed = Object.fromEntries(Object.keys(toSave).filter(k => JSON.stringify(toSave[k]) !== JSON.stringify(req?.[k])).map(k => [k, toSave[k]]));
      const preview = await api.requirements.impactPreview(uid, changed).catch(() => null);
      if (preview?.would_become_suspect?.length) {
        const names = preview.would_become_suspect.map(s => s.id).join(', ');
        if (!await confirmAction({ title: 'Save anyway?', confirm: 'Save',
          body: `Saving this change will mark links from ${names} as suspect for review.${preview.affects_baselines?.length ? `\n\nIt touches baselines: ${preview.affects_baselines.join(', ')}.` : ''}` })) return false;
      }
      const body = extras?.force ? { ...toSave, force: true, reason: extras.reason } : toSave;
      const { rules: effects, ...updated } = await api.requirements.update(uid, body);
      setReq(updated); setDraft(updated);
      // Roll-ups the person ticked in the pop-up are moved now; any others a rule proposes are offered.
      const wanted = extras?.accept || [];
      for (const move of wanted) {
        await api.requirements.transition(move.uid, move.to).catch(e => toast(`Could not move ${move.id}: ${e.message}`, 'error'));
      }
      const offered = (effects?.suggested || []).filter(s => !wanted.some(w => w.uid === s.uid));
      if (offered.length) setSuggested(offered);
      const said = rollupSummary(effects, state.hierarchy);
      if (said) toast(said, 'info', 5000);
      window.dispatchEvent(new Event('groma:tree-changed'));   // the tree shows title and status
      // Inline validation after save
      const issues = await api.validate.single(uid).catch(() => null);
      setValidationIssues(issues);
      const errCount = issues?.errors?.length || 0;
      const warnCount = issues?.warnings?.length || 0;
      if (errCount) toast(`Saved with ${errCount} error(s)`, 'error', 4000);
      else if (warnCount) toast(`Saved (${warnCount} warning(s))`, 'info', 3000);
      else toast('Saved', 'success');
      return true;
    } catch (err) {
      const block = ruleBlock(err);
      if (block) setForceBlock({ block, next: toSave });
      else toast(err.message, 'error');
      return false;
    }
    finally { setSaving(false); }
  };

  const handleCommit = async (message, increment, changeRef) => {
    setSaving(true);
    try {
      if (isDirty) {
        const updated = await api.requirements.update(uid, draft);
        setReq(updated); setDraft(updated);
      }
      const result = await api.requirements.commit(uid, { message, increment, change_ref: changeRef });
      toast(`Committed: ${result.commit_sha?.slice(0, 7)}`, 'success');
      setShowCommit(false);
      dispatch({ type: 'COMMITTED' });
      const updated = await api.requirements.get(uid);
      setReq(updated); setDraft(updated);
    } catch (err) { toast(err.message, 'error'); }
    finally { setSaving(false); }
  };

  if (loading) return <div className="editor-loading"><div className="nt-spinner" /></div>;
  if (!draft) return <div className="editor-empty">Could not load this item.</div>;

  const nfrKeys = enums?.nfr_keys || [];

  // The type decides the label of the main text and which sections show (#389): a story has no Safety,
  // NFR or Approval section and is not written as a shall statement.
  const pres = state.hierarchy?.presentation?.[draft.req_type] || null;
  const has = (section) => !pres || (pres.sections || []).includes(section);
  const isWork = (pres?.family || labelOf.family(draft.req_type, state.hierarchy)) === 'work';
  const govLabel = has('approval') ? 'Verification, Review & History'
    : has('verification') ? 'Verification & History' : 'History & Discussion';
  const tabs = [
    { id: 'content',        label: 'Content'                         },
    { id: 'classification', label: isWork ? 'Planning & Ownership' : 'Classification & Ownership' },
    { id: 'relations',      label: 'Relationships & Links'           },
    { id: 'governance',     label: govLabel                          },
    { id: 'insight',        label: 'Trace, Progress & Quality'       },
  ];

  return (
    <div className="editor">
      {/* Breadcrumb */}
      {breadcrumb.length > 0 && (
        <div className="editor-breadcrumb">
          {breadcrumb.map((crumb, i) => (
            <span key={crumb.uid}>
              {i > 0 && <span className="breadcrumb-sep"> › </span>}
              <button className="breadcrumb-item"
                onClick={() => dispatch({ type: 'SELECT', uid: crumb.uid, artefactType: 'requirement' })}>
                {crumb.id}
              </button>
            </span>
          ))}
          <span className="breadcrumb-sep"> › </span>
          <span className="breadcrumb-current">{draft.id}</span>
        </div>
      )}

      {/* Header */}
      <div className="editor-header">
        <div className="editor-header-left">
          <div className="copy-uid-wrap">
            <span className="editor-id mono">{draft.id}</span>
            <button className="copy-uid-btn" title={`Copy ${draft.id}`}
              onClick={() => navigator.clipboard.writeText(draft.id).then(() => toast(`${draft.id} copied`, 'success', 1500))}>copy</button>
            {draft.id && (
              <button className="copy-uid-btn" title={`Copy a short link to ${draft.id}, for issues, chat and documents`}
                onClick={() => {
                  const link = goLink(draft.id);
                  // The clipboard needs a secure page (https or localhost); elsewhere show the link to copy by hand.
                  (navigator.clipboard ? navigator.clipboard.writeText(link) : Promise.reject())
                    .then(() => toast('Link copied', 'success', 1500))
                    .catch(() => toast(`Link: ${link}`, 'info', 10000));
                }}>link</button>
            )}
          </div>
          <span className="editor-version mono text-muted">v{draft.version}</span>
          <DomainBadge domain={draft.domain} />
          <TypeBadge reqType={draft.req_type} />
          <WorkflowStateWidget uid={uid} status={draft.status} savedStatus={req.status} reqType={draft.req_type} draft={draft} readOnly={!!fromModule}
            stale={approvalStale(req)} onSave={() => handleSave()}
            onTransition={(to, next, save, extras) => {
              const staged = { ...(next || draft), status: to };
              setDraft(staged);
              if (save) handleSave(staged, extras);
            }} />
          {isDirty && <span className="editor-dirty-badge" title="You have unsaved changes -- press Ctrl+S or click Save">● Unsaved changes</span>}
          <RaiseButton item={draft} disabled={isDirty} />
        </div>
        <div className="editor-header-right">

          {can('manage_config') && <button className="nt-btn nt-btn-ghost"
            title="Save this item's type, text and criteria as a template for new items"
            onClick={() => saveAsTemplate(draft, toast)}>Save as template</button>}
          {can('delete') && <button className="nt-btn nt-btn-danger"
            title={`Delete ${draft.id}`}
            onClick={async () => {
              if (!await confirmAction({ title: `Delete ${draft.id}?`, confirm: 'Delete', danger: true,
                body: `"${draft.title}"\n\nThis cannot be undone.` })) return;
              try {
                await api.requirements.delete(uid);
                forgetUnsaved(uid);
                dispatch({ type: 'DESELECT' });
                window.dispatchEvent(new Event('groma:tree-changed'));
                toast(`Deleted ${draft.id}`, 'info');
              } catch (err) { toast(err.message, 'error'); }
            }}>Delete</button>}
          <button className="nt-btn" onClick={() => handleSave()} disabled={!isDirty || saving || !can('write')}
            title={isDirty ? "Save changes (Ctrl+S)" : "No unsaved changes"}>
            {saving ? <span className="nt-spinner" /> : isDirty ? 'Save' : 'Saved ✓'}
          </button>
          <button className="nt-btn nt-btn-primary" onClick={() => setShowCommit(true)} disabled={saving || !can('write')}
            title="Save and create a versioned git commit">
            Save &amp; Commit
          </button>
        </div>
      </div>

      {/* Tab bar */}
      <div className="editor-tabs">
        {tabs.map(t => (
          <button key={t.id}
            className={`editor-tab ${activeTab === t.id ? 'editor-tab--active' : ''}`}
            onClick={() => setActiveTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Validation summary -- always visible */}
      {validationIssues && <div className="editor-validation-bar"><ValidationSummary issues={validationIssues} typeInfo={pres || {}}
        onGo={field => setActiveTab(tabForField(field))} /></div>}
      <StatusStrip uid={uid} isDirty={isDirty} version={draft.version} />
      <WritingStrip uid={uid} version={req?.version} />
      {fromModule
        ? <div className="editor-readonly-bar" role="status">Read-only: this item belongs to the shared module <strong>{fromModule}</strong>. Change it in the module (Requirements, Modules tab) and release a new module version.</div>
        : !can('write') && <div className="editor-readonly-bar" role="status">Read-only: your role can view this item but not change it.</div>}

      {/* Tab panels */}
      <div className="editor-body">
      <fieldset className="editor-fieldset" disabled={!can('write')}>

        {activeTab === 'insight' && <ItemInsight uid={uid} draft={draft} version={draft.version} />}

        {/* ── Content ── */}
        {activeTab === 'content' && (
          <>
            <Section title="Identity" static>
              <div className="field-row">
                <Field label="ID"><input className="nt-input" value={draft.id ?? ''} onChange={e => patch('id', e.target.value)} /></Field>
                <Field label="Parent">
                  <ParentPicker value={draft.parentId} onChange={v => patch('parentId', v)} excludeUid={uid} />
                </Field>
              </div>
              <Field label="Title"><input className="nt-input" value={draft.title ?? ''} onChange={e => patch('title', e.target.value)} /></Field>
            </Section>

            {has('approval') && (
              <Section title="Approval" static>
                <ApprovalSection uid={uid} draft={draft} dirty={isDirty} readOnly={!!fromModule} onChanged={() => loadItem(true)} />
              </Section>
            )}

            <Section title={pres?.description_label || 'Description'} static>
              <Field label={pres?.description_label || 'Shall statement'} help={pres?.description_help}>
                <MarkdownEditor value={draft.content?.description} onChange={v => patchContent('description', v)} rows={7} />
              </Field>
              <DecisionMarkers draft={draft} uid={uid} dirty={isDirty}
                onInsert={text => patchContent('description', text)}
                onChecked={updated => { setReq(updated); setDraft(updated); }} />
              <Field label="Rationale">
                <MarkdownEditor value={draft.content?.rationale} onChange={v => patchContent('rationale', v)} rows={4} />
              </Field>
              <Field label="Extended description" hint="optional">
                <MarkdownEditor value={draft.content?.extended_description} onChange={v => patchContent('extended_description', v)} rows={3} />
              </Field>
            </Section>

            {has('acceptance') && (
              <Section title="Acceptance Criteria" static>
                <ACEditor acs={draft.acceptance_criteria ?? []} onChange={v => patch('acceptance_criteria', v)} enums={enums}
                  suggest={can('write') ? { title: draft.title, description: draft.content?.description, reqType: draft.req_type } : null} />
              </Section>
            )}

            {/* DoR / DoD inline in content tab */}
            {(draft.dor_checklist?.length > 0 || draft.dod_checklist?.length > 0) && (
              <Section title="Ready / Done Checklists">
                <div className="field-row">
                  {draft.dor_checklist?.length > 0 && (
                    <Field label="Definition of Ready">
                      {draft.dor_checklist.map((item, i) => (
                        <label key={i} className="checklist-item">
                          <input type="checkbox" checked={item.checked}
                            onChange={e => {
                              const updated = draft.dor_checklist.map((it, j) => j === i ? { ...it, checked: e.target.checked } : it);
                              patch('dor_checklist', updated);
                            }} />
                          <span>{item.item}</span>
                        </label>
                      ))}
                    </Field>
                  )}
                  {draft.dod_checklist?.length > 0 && (
                    <Field label="Definition of Done">
                      {draft.dod_checklist.map((item, i) => (
                        <label key={i} className="checklist-item">
                          <input type="checkbox" checked={item.checked}
                            onChange={e => {
                              const updated = draft.dod_checklist.map((it, j) => j === i ? { ...it, checked: e.target.checked } : it);
                              patch('dod_checklist', updated);
                            }} />
                          <span>{item.item}</span>
                        </label>
                      ))}
                    </Field>
                  )}
                </div>
              </Section>
            )}
          </>
        )}

        {/* ── Classification ── */}
        {activeTab === 'classification' && (
          <>
            <Section title="Status &amp; Priority">
              <div className="field-row">
                <Field label="Status"><StatusSelect wf={resolveWorkflow(draft.req_type, state.hierarchy, state.workflow)} saved={req.status}
                  value={draft.status} options={enums?.status || []} onChange={v => patch('status', v)} /></Field>
                <Field label="Priority"><EnumSelect value={draft.priority} options={enums?.priority || []} onChange={v => patch('priority', v)} nullable={false} /></Field>
              </div>
              <div className="field-row">
                <Field label="Type"><EnumSelect value={draft.req_type} options={enums?.req_type || []} onChange={v => patch('req_type', v)} nullable={false} /></Field>
                <Field label="Domain">
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <EnumSelect aria-label="Domain" value={draft.domain} options={enums?.domain || []} onChange={v => patch('domain', v)} />
                    <DomainBadge domain={draft.domain} />
                  </div>
                </Field>
              </div>
              <div className="field-row">
                <Field label="Risk"><EnumSelect value={draft.risk} options={enums?.risk_level || []} onChange={v => patch('risk', v)} /></Field>
                <Field label="Component"><EnumSelect value={draft.component} options={enums?.component || []} onChange={v => patch('component', v)} /></Field>
              </div>
            </Section>

            <Section title="Ownership &amp; Assignment">
              <div className="field-row">
                <Field label="Owner" hint="accountable person">
                  <ControlledListEditor items={draft.owner ? [draft.owner] : []}
                    onChange={v => patch('owner', v[v.length - 1] || null)}
                    vocabulary={enums?.owner || []} placeholder="Select owner..." allowFreeText={true} />
                </Field>
                <Field label="Assignee" hint="doing the work">
                  <input className="nt-input" value={draft.assignee ?? ''} placeholder="e.g. alice"
                    onChange={e => patch('assignee', e.target.value || null)} />
                </Field>
              </div>
              <div className="field-row">
                <Field label="Allocated Teams" hint="from vocabulary">
                  <ControlledListEditor items={draft.allocated_to ?? []} onChange={v => patch('allocated_to', v)}
                    vocabulary={enums?.team || []} placeholder="Select team..." />
                </Field>
                <Field label="Tags">
                  <ControlledListEditor items={draft.tags ?? []} onChange={v => patch('tags', v)}
                    vocabulary={enums?.tags || []} placeholder="Select tag..." />
                </Field>
              </div>
            </Section>

            <Section title="Planning">
              <div className="field-row">
                <Field label="Iteration"><input className="nt-input" value={draft.iteration ?? ''} placeholder="Sprint-3, PI-2…"
                  onChange={e => patch('iteration', e.target.value || null)} /></Field>
                <Field label={`Estimate (${enums?.estimate_unit || 'pts'})`}>
                  <input className="nt-input" type="number" min="0" step="0.5" value={draft.estimate ?? ''}
                    onChange={e => patch('estimate', e.target.value ? parseFloat(e.target.value) : null)} />
                </Field>
              </div>
              <div className="field-row">
                <Field label="Feature"><EnumSelect value={draft.feature} options={enums?.feature || []} onChange={v => patch('feature', v)} /></Field>
                <Field label="Discipline"><EnumSelect value={draft.discipline} options={enums?.discipline || []} onChange={v => patch('discipline', v)} /></Field>
              </div>
            </Section>

            {has('safety') && <Section title="Safety" defaultOpen={false}>
              <div className="field-row">
                <Field label="Safety Related">
                  <label className="toggle-label">
                    <input type="checkbox" checked={draft.safety_related ?? false} onChange={e => patch('safety_related', e.target.checked)} />
                    <span style={{ marginLeft: 6 }}>Safety related</span>
                  </label>
                </Field>
                <Field label="Safety Classification" hint="from vocabulary">
                  <ControlledListEditor items={draft.safety_classification ? [draft.safety_classification] : []}
                    onChange={v => patch('safety_classification', v[v.length - 1] || null)}
                    vocabulary={enums?.safety_class || []} placeholder="e.g. SIL-2…" allowFreeText={true} />
                </Field>
              </div>
            </Section>}
          </>
        )}

        {/* ── Relations ── */}
        {activeTab === 'relations' && (
          <>
            <Section title="Relationships">
              <RelationshipsEditor rels={draft.relationships ?? []} onChange={v => patch('relationships', v)}
                enums={enums} excludeUid={uid} onClearSuspect={clearSuspect} />
            </Section>
            <Section title="External Links">
              <LinksEditor links={draft.links ?? []} onChange={v => patch('links', v)} enums={enums} />
            </Section>
            {has('nfr') && <Section title="Constraints &amp; Assumptions" defaultOpen={false}>
              <Field label="Constraints">
                <StringListEditor items={draft.constraints ?? []} onChange={v => patch('constraints', v)} placeholder="Add constraint…" />
              </Field>
              <Field label="Assumptions">
                <StringListEditor items={draft.assumptions ?? []} onChange={v => patch('assumptions', v)} placeholder="Add assumption…" />
              </Field>
            </Section>}
            {has('nfr') && <Section title="NFR Constraints" defaultOpen={false}>
              <NfrEditor nfr={draft.nfr ?? {}} nfrKeys={nfrKeys} onChange={v => patch('nfr', v)} />
            </Section>}
            {state.hierarchy?.type_fields?.[draft.req_type]?.length > 0 && (
              <Section title="Strategic Fields">
                <StrategicFieldsEditor fields={state.hierarchy.type_fields[draft.req_type]}
                  values={draft.custom_fields ?? {}} onChange={v => patch('custom_fields', v)} />
              </Section>
            )}
            {enums?._customFieldSchema?.length > 0 && (
              <Section title="Custom Fields">
                <CustomFieldsValueEditor schema={enums._customFieldSchema}
                  values={draft.custom_fields ?? {}} onChange={v => patch('custom_fields', v)} />
              </Section>
            )}
            {has('nfr') && <Section title="Attributes" defaultOpen={false}>
              <AttributesEditor attrs={draft.attributes ?? {}} onChange={v => patch('attributes', v)} />
            </Section>}
          </>
        )}

        {/* ── Governance ── */}
        {activeTab === 'governance' && (
          <>
            {has('verification') && <Section title="Verification">
              <div className="field-row">
                <Field label="Method"><EnumSelect value={draft.verification_method} options={enums?.verification_method || []} onChange={v => patch('verification_method', v)} /></Field>
                <Field label="Status"><EnumSelect value={draft.verification?.status} options={enums?.verification_status || []} onChange={v => patchBlock('verification', 'status', v)} /></Field>
              </div>
              <div className="field-row">
                <Field label="Verified Date">
                  <input className="nt-input" type="date" value={draft.verification?.verified_date?.slice(0, 10) ?? ''}
                    onChange={e => patchBlock('verification', 'verified_date', e.target.value || null)} />
                </Field>
              </div>
              <Field label="Note">
                <textarea className="nt-textarea" value={draft.verification?.note ?? ''} rows={2}
                  onChange={e => patchBlock('verification', 'note', e.target.value)} />
              </Field>
              {can('write') && draft.verification_method === 'test' && (
                <SuggestTests uid={uid} dirty={isDirty} acs={draft.acceptance_criteria ?? []}
                  onChange={v => patch('acceptance_criteria', v)} />
              )}
            </Section>}

            {/* Approval is recorded only by "Approve this version" in the Approval section (#391). */}
            {has('approval') && <Section title="Review" defaultOpen={false}>
              <div className="field-row">
                <Field label="Last Reviewed">
                  <input className="nt-input" type="date" value={draft.review?.last_reviewed?.slice(0, 10) ?? ''}
                    onChange={e => patchBlock('review', 'last_reviewed', e.target.value || null)} />
                </Field>
              </div>
              <Field label="Reviewers">
                <ControlledListEditor items={draft.review?.reviewers ?? []}
                  onChange={v => patchBlock('review', 'reviewers', v)}
                  vocabulary={enums?.owner || []} placeholder="Select reviewer..." allowFreeText={true} />
              </Field>
              <Field label="Review Note">
                <textarea className="nt-textarea" value={draft.review?.note ?? ''} rows={2}
                  onChange={e => patchBlock('review', 'note', e.target.value)} />
              </Field>
            </Section>}

            <Section title="Implementation" defaultOpen={false}>
              <div className="field-row">
                <Field label="Status"><EnumSelect value={draft.implementation?.status} options={enums?.implementation_status || []} onChange={v => patchBlock('implementation', 'status', v)} /></Field>
                <Field label="Branch">
                  <input className="nt-input" value={draft.implementation?.branch ?? ''} placeholder="feature/..."
                    onChange={e => patchBlock('implementation', 'branch', e.target.value || null)} />
                </Field>
              </div>
            </Section>

            <Section title="History">
              {!history && <div className="sidebar-loading"><div className="nt-spinner" /></div>}
              {history && (history.in_file?.length === 0 && history.git?.length === 0) && (
                <div style={{ color: 'var(--nt-subtle-text)', fontSize: 12 }}>No history yet. Commit to start tracking versions.</div>
              )}
              {history && (
                <div className="history-list">
                  {history.in_file?.map((h, i) => (
                    <div key={i} className="hist-row">
                      <span className="mono text-muted" style={{ fontSize: 12 }}>v{h.version}</span>
                      <span className="text-secondary" style={{ fontSize: 12 }}>{h.date?.slice(0, 10)}</span>
                      <span style={{ fontSize: 12 }}>{h.summary}</span>
                      {h.commit_sha && <span className="mono text-muted" style={{ fontSize: 12 }}>{h.commit_sha?.slice(0,7)}</span>}
                    </div>
                  ))}
                  {history.git?.length > 0 && <div className="hist-heading">Commits that changed this item</div>}
                  {history.git?.map((g, i) => (
                    <div key={`g${i}`} className="hist-row" data-testid="git-commit" style={{ borderTop: i === 0 ? '1px solid var(--nt-border)' : undefined }}>
                      {g.url
                        ? <a className="mono" style={{ fontSize: 12 }} href={g.url} target="_blank" rel="noopener noreferrer" title={`Open commit ${g.sha}`}>{g.sha?.slice(0, 7)}</a>
                        : <span className="mono" style={{ fontSize: 12, color: 'var(--nt-accent)' }} title={g.sha}>{g.sha?.slice(0, 7)}</span>}
                      <span className="text-secondary" style={{ fontSize: 12 }}>{g.date?.slice(0, 10)}</span>
                      <span style={{ fontSize: 12 }}>{g.subject}</span>
                      <span className="text-muted" style={{ fontSize: 12 }}>{g.author_name}</span>
                    </div>
                  ))}
                </div>
              )}
            </Section>

            {has('attachments') && <Section title="Attachments" defaultOpen={false}>
              <AttachmentsSection uid={uid} />
            </Section>}

            {has('discussion') && <Section title="Discussion" defaultOpen={!has('approval')}>
              <CommentsSection uid={uid} currentUser={enums?._current_user || 'user'} />
            </Section>}
          </>
        )}

      </fieldset>
      </div>{/* end editor-body */}

      {forceBlock && (
        <ForceDialog block={forceBlock.block} onCancel={() => setForceBlock(null)}
          onForce={(reason) => { const f = forceBlock; setForceBlock(null); handleSave(f.next, { force: true, reason }); }} />
      )}
      {suggested && (
        <SuggestDialog suggestions={suggested} onDismiss={() => setSuggested(null)}
          onAccept={async (picked) => {
            setSuggested(null);
            for (const move of picked) {
              await api.requirements.transition(move.uid, move.to).catch(e => toast(`Could not move ${move.id}: ${e.message}`, 'error'));
            }
            window.dispatchEvent(new Event('groma:tree-changed'));
          }} />
      )}

      {showCommit && (
        <CommitModal
          onClose={() => setShowCommit(false)}
          onCommit={handleCommit}
          saving={saving}
          item={draft}
          defaultMessage={`Update ${draft.id}: ${draft.title?.slice(0, 60) ?? ''}`}
          changes={isDirty ? 'Unsaved changes will be committed.' : 'No unsaved changes -- creates a version marker.'}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Principle editor
// ---------------------------------------------------------------------------
function PrincipleEditor({ uid }) {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  const { enums } = state;
  const [data, setData]       = useState(null);
  const [draft, setDraft]     = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving]   = useState(false);
  const [showCommit, setShowCommit] = useState(false);

  useEffect(() => {
    setLoading(true);
    api.principles.get(uid)
      .then(d => { setData(d); setDraft(d); })
      .catch(err => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  }, [uid]);

  const isDirty = JSON.stringify(draft) !== JSON.stringify(data);
  useUnsaved(uid, isDirty, { label: draft?.id, save: () => handleSave(), discard: () => setDraft(data) });

  const patch = useCallback((field, value) => setDraft(d => ({ ...d, [field]: value })), []);
  const patchContent = useCallback((field, value) => setDraft(d => ({ ...d, content: { ...d.content, [field]: value } })), []);

  const handleSave = async () => {
    setSaving(true);
    try {
      const updated = await api.principles.update(uid, draft);
      setData(updated); setDraft(updated);
      principlesChanged();
      toast('Saved', 'success');
      return true;
    } catch (err) { toast(err.message, 'error'); return false; }
    finally { setSaving(false); }
  };

  const handleCommit = async (message, increment) => {
    setSaving(true);
    try {
      if (isDirty) {
        const updated = await api.principles.update(uid, draft);
        setData(updated); setDraft(updated);
      }
      const result = await api.principles.commit(uid, { message, increment });
      toast(`Committed: ${result.commit_sha?.slice(0, 7)}`, 'success');
      setShowCommit(false);
      dispatch({ type: 'COMMITTED' });
      principlesChanged();
      const updated = await api.principles.get(uid);
      setData(updated); setDraft(updated);
    } catch (err) { toast(err.message, 'error'); }
    finally { setSaving(false); }
  };

  useEffect(() => {
    const handler = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (isDirty && !saving) handleSave(); }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [isDirty, saving, draft]);

  if (loading) return <div className="editor-loading"><div className="nt-spinner" /></div>;
  if (!draft) return <div className="editor-empty">Could not load principle.</div>;

  return (
    <div className="editor">
      <div className="editor-header">
        <div className="editor-header-left">
          <span className="editor-id mono">{draft.id}</span>
          <span className="editor-version mono text-muted">v{draft.version}</span>
          <span className="badge" style={{ background: 'var(--nt-subtle)', color: 'var(--nt-subtle-text)', fontSize: 12 }}>Principle</span>
          {isDirty && <span className="editor-dirty-badge" title="You have unsaved changes -- press Ctrl+S or click Save">● Unsaved changes</span>}
        </div>
        <div className="editor-header-right">
          {can('delete') && <button className="nt-btn nt-btn-danger"
            onClick={async () => {
              if (!await confirmAction({ title: `Delete ${draft.id}?`, confirm: 'Delete', danger: true,
                body: `"${draft.title}"\n\nThis cannot be undone.` })) return;
              try {
                await api.principles.delete(uid);
                forgetUnsaved(uid);
                dispatch({ type: 'DESELECT' });
                principlesChanged();
                toast(`Deleted ${draft.id}`, 'info');
              } catch (err) { toast(err.message, 'error'); }
            }}>Delete</button>}
          <button className="nt-btn" onClick={handleSave} disabled={!isDirty || saving}
            title={isDirty ? "Save changes (Ctrl+S)" : "No unsaved changes"}>
            {saving ? <span className="nt-spinner" /> : isDirty ? 'Save' : 'Saved ✓'}
          </button>
          <button className="nt-btn nt-btn-primary" onClick={() => setShowCommit(true)} disabled={saving}
            title="Save and create a versioned git commit">
            Save &amp; Commit
          </button>
        </div>
      </div>

      {!can('write') && <div className="editor-readonly-bar" role="status">Read-only: your role can view this item but not change it.</div>}
      <div className="editor-body">
      <fieldset className="editor-fieldset" disabled={!can('write')}>
        <Section title="Identity" static>
          <Field label="ID"><input className="nt-input" value={draft.id ?? ''} onChange={e => patch('id', e.target.value)} /></Field>
          <Field label="Title"><input className="nt-input" value={draft.title ?? ''} onChange={e => patch('title', e.target.value)} /></Field>
          <div className="field-row">
            <PlacementFields area={draft.area} category={draft.category} disabled={!can('write')}
              onChange={p => setDraft(d => ({ ...d, ...p }))} />
          </div>
          <div className="field-row">
            <Field label="Owner">
              <ControlledListEditor items={draft.owner ? [draft.owner] : []}
                onChange={v => patch('owner', v[v.length - 1] || null)}
                vocabulary={enums?.owner || []} placeholder="Select owner..." allowFreeText />
            </Field>
          </div>
          <Field label="Tags">
            <ControlledListEditor items={draft.tags ?? []} onChange={v => patch('tags', v)}
              vocabulary={enums?.tags || []} placeholder="Add tag..." />
          </Field>
        </Section>

        <Section title="Content" static>
          <Field label="Statement">
            <MarkdownEditor value={draft.content?.description} onChange={v => patchContent('description', v)} rows={5} />
          </Field>
          <Field label="Rationale">
            <MarkdownEditor value={draft.content?.rationale} onChange={v => patchContent('rationale', v)} rows={3} />
          </Field>
          <Field label="Implications">
            <MarkdownEditor value={draft.content?.implications} onChange={v => patchContent('implications', v)} rows={3} />
          </Field>
          <Field label="Exceptions">
            <MarkdownEditor value={draft.content?.exceptions} onChange={v => patchContent('exceptions', v)} rows={2} />
          </Field>
        </Section>

        <Section title="Approval" defaultOpen={false}>
          <div className="field-row">
            <Field label="Status">
              <EnumSelect value={draft.approval?.status} options={enums?.approval_status || []}
                onChange={v => patch('approval', { ...draft.approval, status: v })} />
            </Field>
            <Field label="Approved By">
              <ControlledListEditor items={draft.approval?.approved_by ? [draft.approval.approved_by] : []}
                onChange={v => patch('approval', { ...draft.approval, approved_by: v[v.length - 1] || null })}
                vocabulary={enums?.owner || []} placeholder="Select person..." allowFreeText />
            </Field>
          </div>
        </Section>
      </fieldset>
      </div>

      {showCommit && (
        <CommitModal onClose={() => setShowCommit(false)} onCommit={handleCommit} saving={saving} item={draft}
          defaultMessage={`Update ${draft.id}: ${draft.title?.slice(0, 60) ?? ''}`} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
/** A list edited as text. What is typed stays as typed; the value follows it. */
function ParsedText({ label, as, value, onChange, rows }) {
  const [text, setText] = useState(() => as.format(value));
  const last = useRef(value);
  useEffect(() => { if (value !== last.current) { last.current = value; setText(as.format(value)); } }, [value]);
  const change = (e) => { setText(e.target.value); last.current = as.parse(e.target.value, value); onChange(last.current); };
  return rows ? <textarea className="nt-textarea" aria-label={label} rows={rows} value={text} onChange={change} />
    : <input className="nt-input" aria-label={label} value={text} onChange={change} />;
}

// Decision editor. A decision that is still needed is Pending (stored as `proposed`) until it is accepted (#371).
// ---------------------------------------------------------------------------
function DecisionEditor({ uid }) {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  const { enums } = state;
  const [data, setData]       = useState(null);
  const [draft, setDraft]     = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving]   = useState(false);
  const [showCommit, setShowCommit] = useState(false);

  useEffect(() => {
    setLoading(true);
    api.decisions.get(uid)
      .then(d => { setData(d); setDraft(d); })
      .catch(err => toast(err.message, 'error'))
      .finally(() => setLoading(false));
  }, [uid]);

  const isDirty = JSON.stringify(draft) !== JSON.stringify(data);
  useUnsaved(uid, isDirty, { label: draft?.id, save: () => handleSave(), discard: () => setDraft(data) });

  const patch = useCallback((field, value) => setDraft(d => ({ ...d, [field]: value })), []);
  const patchContent = useCallback((field, value) => setDraft(d => ({ ...d, content: { ...d.content, [field]: value } })), []);

  const handleSave = async () => {
    setSaving(true);
    try {
      const updated = await api.decisions.update(uid, draft);
      setData(updated); setDraft(updated);
      window.dispatchEvent(new Event('groma:tree-changed'));   // the list beside it shows title and status
      toast('Saved', 'success');
      return true;
    } catch (err) { toast(err.message, 'error'); return false; }
    finally { setSaving(false); }
  };

  const handleCommit = async (message, increment) => {
    setSaving(true);
    try {
      if (isDirty) {
        const updated = await api.decisions.update(uid, draft);
        setData(updated); setDraft(updated);
      }
      const result = await api.decisions.commit(uid, { message, increment });
      toast(`Committed: ${result.commit_sha?.slice(0, 7)}`, 'success');
      setShowCommit(false);
      dispatch({ type: 'COMMITTED' });
      const updated = await api.decisions.get(uid);
      setData(updated); setDraft(updated);
    } catch (err) { toast(err.message, 'error'); }
    finally { setSaving(false); }
  };

  const [showResolve, setShowResolve] = useState(false);
  const handleResolve = async (body) => {
    await api.decisions.accept(uid, body);
    const updated = await api.decisions.get(uid);
    setData(updated); setDraft(updated);
    setShowResolve(false);
    dispatch({ type: 'COMMITTED' });
    toast('Decision accepted. Requirements that refer to it are asked to check their wording.', 'success');
  };
  const handleReject = async () => {
    const reason = await askText(`Why is ${draft.id} rejected?`, { okLabel: 'Reject', multiline: true });
    if (!reason) return;
    try {
      const updated = await api.decisions.reject(uid, { decision: reason });
      setData({ ...data, ...updated }); setDraft({ ...draft, ...updated });
      dispatch({ type: 'COMMITTED' });
      toast(`${draft.id} rejected`, 'info');
    } catch (err) { toast(err.message, 'error'); }
  };

  useEffect(() => {
    const handler = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (isDirty && !saving) handleSave(); }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [isDirty, saving, draft]);

  if (loading) return <div className="editor-loading"><div className="nt-spinner" /></div>;
  if (!draft) return <div className="editor-empty">Could not load this decision.</div>;

  const isPending = ['proposed', 'open', 'in_progress'].includes(draft.status);
  const atam = draft.content?.atam;
  const patchAtam = (field, value) => patchContent('atam', { ...atam, [field]: value });
  const statusLabel = decisionStatusLabel(draft.status);
  const STATUS_COLOURS = { Pending: 'var(--nt-warn)', Accepted: 'var(--nt-ok)', Rejected: 'var(--nt-bad)',
    Superseded: 'var(--nt-muted)' };
  const waiting = draft.referenced_by ?? draft.affected_requirements ?? [];
  const reqLabel = (reqUid) => {
    const r = draft.waiting?.find(x => x.uid === reqUid);
    return r ? `${r.id} ${r.title}` : reqUid.slice(0, 12);
  };

  return (
    <div className="editor">
      <div className="editor-header">
        <div className="editor-header-left">
          <span className="editor-id mono">{draft.id}</span>
          <span className="editor-version mono text-muted">v{draft.version}</span>
          <span className="badge" data-testid="decision-status" style={{
            background: STATUS_COLOURS[statusLabel] + '20',
            color: STATUS_COLOURS[statusLabel],
            fontSize: 12
          }}>{statusLabel}</span>
          {draft.in_progress && isPending && <span className="badge" style={{ fontSize: 12 }}>Being worked on</span>}
          {draft.aliases?.length > 0 && <span className="text-muted" style={{ fontSize: 12 }}>was {draft.aliases.join(', ')}</span>}
          {isDirty && <span className="editor-dirty-badge" title="You have unsaved changes -- press Ctrl+S or click Save">● Unsaved changes</span>}
        </div>
        <div className="editor-header-right">
          {isPending && can('write') && (<>
            <button className="nt-btn" onClick={handleReject}>Reject</button>
            <button className="nt-btn nt-btn-primary" style={{ background: 'var(--nt-ok)' }}
              onClick={() => setShowResolve(true)}>Accept decision</button>
          </>)}
          {can('delete') && <button className="nt-btn nt-btn-danger"
            onClick={async () => {
              if (!await confirmAction({ title: `Delete ${draft.id}?`, confirm: 'Delete', danger: true,
                body: `"${draft.title}"\n\nThis cannot be undone.` })) return;
              try {
                await api.decisions.delete(uid);
                forgetUnsaved(uid);
                dispatch({ type: 'DESELECT' });
                window.dispatchEvent(new Event('groma:tree-changed'));
                toast(`Deleted ${draft.id}`, 'info');
              } catch (err) { toast(err.message, 'error'); }
            }}>Delete</button>}
          <button className="nt-btn" onClick={handleSave} disabled={!isDirty || saving}
            title={isDirty ? "Save changes (Ctrl+S)" : "No unsaved changes"}>
            {saving ? <span className="nt-spinner" /> : isDirty ? 'Save' : 'Saved ✓'}
          </button>
          <button className="nt-btn nt-btn-primary" onClick={() => setShowCommit(true)} disabled={saving}
            title="Save and create a versioned git commit">
            Save &amp; Commit
          </button>
        </div>
      </div>

      <div className="editor-body">
        <Section title="Identity" static>
          <Field label="Title"><input className="nt-input" value={draft.title ?? ''} onChange={e => patch('title', e.target.value)} /></Field>
          <div className="field-row">
            <Field label="Status">
              <select className="nt-select" value={isPending ? 'proposed' : draft.status} onChange={e => patch('status', e.target.value)}
                aria-label="Status">
                {DECISION_TABS.filter(([v]) => v).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </select>
            </Field>
            <Field label="Priority">
              <EnumSelect value={draft.priority} options={enums?.priority || ['critical','high','medium','low']}
                onChange={v => patch('priority', v)} nullable={false} />
            </Field>
          </div>
          <div className="field-row">
            <Field label="Owner">
              <ControlledListEditor items={draft.owner ? [draft.owner] : []}
                onChange={v => patch('owner', v[v.length - 1] || null)}
                vocabulary={enums?.owner || []} placeholder="Select owner..." allowFreeText />
            </Field>
            <Field label="Needed by">
              <input className="nt-input" type="date" value={draft.due?.slice(0, 10) ?? ''}
                onChange={e => patch('due', e.target.value || null)} />
            </Field>
          </div>
        </Section>

        <Section title="Content" static>
          <Field label="What has to be decided">
            <MarkdownEditor value={draft.content?.description} onChange={v => patchContent('description', v)} rows={4} />
          </Field>
          <Field label="Impact">
            <MarkdownEditor value={draft.content?.impact} onChange={v => patchContent('impact', v)} rows={3} />
          </Field>
          <Field label="Context">
            <MarkdownEditor value={draft.content?.context} onChange={v => patchContent('context', v)} rows={3} />
          </Field>
          <Field label="Decided when">
            <MarkdownEditor value={draft.content?.resolution_criteria} onChange={v => patchContent('resolution_criteria', v)} rows={2} />
          </Field>
          {(draft.resolved_into || draft.resolves?.length > 0) && (
            <div className="field" data-testid="decision-links">
              {draft.resolved_into && <div>Resolved into <button className="rel-target-link"
                onClick={() => dispatch({ type: 'SELECT', uid: draft.resolved_into.uid, artefactType: draft.resolved_into.type })}>{draft.resolved_into.id}: {draft.resolved_into.title}</button></div>}
              {draft.resolves?.map(q => <div key={q.uid}>Resolves <button className="rel-target-link"
                onClick={() => dispatch({ type: 'SELECT', uid: q.uid, artefactType: q.type })}>{q.id}: {q.title}</button></div>)}
            </div>
          )}
          {draft.content?.resolution && (
            <Field label="Decision">
              <MarkdownEditor value={draft.content?.resolution} onChange={v => patchContent('resolution', v)} rows={3} />
            </Field>
          )}
        </Section>

        <Section title="Options" static>
          <Field label="Options, one per line: name | + pros; ... | - cons; ...">
            <ParsedText label="Options" as={OPTION_LINES} rows={4} value={draft.content?.options} onChange={v => patchContent('options', v)} />
          </Field>
          <Field label="Chosen option">
            <input className="nt-input" aria-label="Chosen option" value={draft.content?.chosen_option ?? ''} onChange={e => patchContent('chosen_option', e.target.value || null)} />
          </Field>
          <Field label="Rationale">
            <MarkdownEditor value={draft.content?.rationale} onChange={v => patchContent('rationale', v)} rows={3} />
          </Field>
          <label style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <input type="checkbox" checked={!!atam?.enabled} onChange={e => patchContent('atam', { ...(atam || {}), enabled: e.target.checked })} /> ATAM analysis</label>
          {atam?.enabled && <>
            <Field label="Quality attributes, separated by commas">
              <ParsedText label="Quality attributes" as={ATTRIBUTE_LIST} value={atam.quality_attributes} onChange={v => patchAtam('quality_attributes', v)} /></Field>
            <Field label="Sensitivity points, one per line (attribute: description)">
              <ParsedText label="Sensitivity points" as={SENSITIVITY_LINES} rows={2} value={atam.sensitivity_points} onChange={v => patchAtam('sensitivity_points', v)} /></Field>
            <Field label="Trade-off points, one per line (a+b: description)">
              <ParsedText label="Trade-off points" as={TRADEOFF_LINES} rows={2} value={atam.tradeoff_points} onChange={v => patchAtam('tradeoff_points', v)} /></Field>
            <Field label="Risks, one per line">
              <ParsedText label="Risks" as={LINE_LIST} rows={2} value={atam.risks} onChange={v => patchAtam('risks', v)} /></Field>
          </>}
        </Section>

        <Section title={`Requirements waiting on this (${waiting.length})`} defaultOpen={waiting.length > 0}>
          {isPending && waiting.length > 0 && (
            <div className="decision-blocks" role="status">
              {waiting.length} requirement(s) refer to this decision. With the approval gate on, they cannot be approved until it is accepted.
            </div>
          )}
          {waiting.filter(u => !(draft.affected_requirements ?? []).includes(u)).map(reqUid => (
            <div key={reqUid} className="rel-row">
              <button className="rel-target-link" onClick={() => dispatch({ type: 'SELECT', uid: reqUid, artefactType: 'requirement' })}>
                {reqLabel(reqUid)}
              </button>
              <span className="text-muted" style={{ fontSize: 12 }}>named in its text</span>
            </div>
          ))}
          <div style={{ marginBottom: 8, fontSize: 12, color: 'var(--nt-muted)' }}>
            Requirements linked to this decision:
          </div>
          {(draft.affected_requirements ?? []).map((reqUid, i) => (
            <div key={reqUid} className="rel-row">
              <button className="rel-target-link" onClick={() => dispatch({ type: 'SELECT', uid: reqUid, artefactType: 'requirement' })}>
                {reqLabel(reqUid)}
              </button>
              <button className="string-list-remove" aria-label="Remove link"
                onClick={() => patch('affected_requirements', draft.affected_requirements.filter((_, j) => j !== i))}>✕</button>
            </div>
          ))}
          <div style={{ marginTop: 8 }}>
            <input className="nt-input" aria-label="Search requirements to link" placeholder="Search requirements to link..." style={{ fontSize: 12, padding: '4px 8px' }}
              onKeyDown={async (e) => {
                if (e.key === 'Enter' && e.target.value.trim()) {
                  const results = await api.search(e.target.value.trim(), 5).catch(() => []);
                  if (results.length === 1) {
                    patch('affected_requirements', [...(draft.affected_requirements ?? []), results[0].uid]);
                    e.target.value = '';
                  } else {
                    toast(results.length === 0 ? 'No results' : `${results.length} results -- be more specific`, 'info', 3000);
                  }
                }
              }} />
          </div>
        </Section>
      </div>

      {showResolve && <ResolveDialog tbd={draft} onResolved={handleResolve} onClose={() => setShowResolve(false)} />}
      {showCommit && (
        <CommitModal onClose={() => setShowCommit(false)} onCommit={handleCommit} saving={saving} item={draft}
          defaultMessage={`Update ${draft.id}: ${draft.title?.slice(0, 60) ?? ''}`} />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Empty state
// ---------------------------------------------------------------------------
function EditorEmpty() {
  const { state } = useApp();
  // Decisions and principles have their own create buttons beside the list; nothing to quick-create here.
  if (state.area === 'decisions' || state.area === 'principles') {
    return (
      <div className="editor-onboarding">
        <div className="editor-onboarding-hero">
          <div className="editor-onboarding-icon">◈</div>
          <div className="editor-onboarding-title">Select {state.area === 'decisions' ? 'a decision' : 'a principle'}</div>
          <div className="editor-onboarding-sub">
            {state.area === 'decisions' ? 'Or record one that is needed with + New decision.' : 'Or add one from the list.'}
          </div>
        </div>
      </div>
    );
  }
  return <EditorStart />;
}

function EditorStart() {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  // The types and templates of this area: requirements here, work items in Work (#373, #448).
  const family = state.area === 'work' ? 'work' : 'requirement';
  const templates = (state.templates || [])
    .filter(t => labelOf.family(t.fields?.req_type || 'functional', state.hierarchy) === family).slice(0, 4);
  const hasProduct = !!state.activeProduct;
  const [quick, setQuick] = useState([]);
  const canCreate = can('write');

  useEffect(() => {
    let live = true;
    api.hierarchy.get().then(h => { if (live) setQuick(quickTypes(h).filter(q => labelOf.family(q.id, h) === family)); }).catch(() => {});
    return () => { live = false; };
  }, [state.activeProduct, state.area]);

  const opts = { dispatch, toast, hierarchy: state.hierarchy, hasProduct, product: state.activeProduct?.id };
  const createQuick = (q) => createNew({ type: q.id, typeLabel: q.label }, opts);
  const createTemplate = (t) => createNew(fromTemplate(t), opts);

  return (
    <div className="editor-onboarding">
      <div className="editor-onboarding-hero">
        <div className="editor-onboarding-icon">◈</div>
        <div className="editor-onboarding-title">Select an item to edit</div>
        <div className="editor-onboarding-sub">
          {canCreate ? 'Or create something new. ' : ''}Press <kbd>?</kbd> for help and templates.
        </div>
      </div>

      {canCreate && (
      <div className="editor-onboarding-cols">
        {/* Quick create: the types this repository's hierarchy defines */}
        <div className="editor-onboarding-card">
          <div className="editor-onboarding-card-title">Quick create</div>
          <div className="editor-onboarding-quick">
            {quick.map(q => (
              <button key={q.id} className="editor-quick-btn" data-testid={`quick-${q.id}`}
                onClick={() => createQuick(q)}>
                <span className="editor-quick-icon">{q.icon}</span>
                <span className="editor-quick-label">{q.label}</span>
                <span className="editor-quick-desc">{q.desc}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Templates: create the item straight away */}
        {templates.length > 0 && (
          <div className="editor-onboarding-card">
            <div className="editor-onboarding-card-title">From template</div>
            <div className="editor-onboarding-quick">
              {templates.map(t => (
                <button key={t.id} className="editor-quick-btn" data-testid={`template-${t.id}`}
                  onClick={() => createTemplate(t)}>
                  <span className="editor-quick-icon">◫</span>
                  <span className="editor-quick-label">{t.label}</span>
                  <span className="editor-quick-desc">{t.description || ''}</span>
                </button>
              ))}
            </div>
            <button className="editor-onboarding-more"
              onClick={() => dispatch({ type: 'TOGGLE_PANEL', key: '_showHelp', value: 'templates' })}>
              View all templates →
            </button>
          </div>
        )}
      </div>
      )}

      <div className="editor-onboarding-tips">
        <div className="editor-onboarding-tip"><kbd>Ctrl+K</kbd> Global search</div>
        <div className="editor-onboarding-tip"><kbd>?</kbd> Help &amp; About</div>
        <div className="editor-onboarding-tip"><kbd>Ctrl+S</kbd> Save</div>
      </div>
    </div>
  );
}

export default function Editor() {
  const { state } = useApp();
  const { selectedUid, selectedType } = state;
  if (!selectedUid) return <EditorEmpty />;
  // Module group nodes have a synthetic uid like __module__comms-security
  // Show a read-only info panel instead of trying to load it as a requirement
  if (selectedUid?.startsWith('__module__')) {
    const modId = selectedUid.replace('__module__', '');
    return (
      <div className="editor" style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 20 }}>📦</span>
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>Module: {modId}</div>
            <div style={{ fontSize: 12, color: 'var(--nt-subtle-text)', marginTop: 2 }}>
              This is a shared requirement module included in this product.
            </div>
          </div>
        </div>
        <div style={{ fontSize: 13, color: 'var(--nt-muted)', lineHeight: 1.6, background: 'var(--nt-subtle)', padding: '12px 16px', borderRadius: 6, border: '1px solid var(--nt-border)' }}>
          Module requirements are read-only in this product. To edit them, modify the files in{' '}
          <code style={{ fontFamily: 'var(--nt-font-mono)', fontSize: 12 }}>modules/{modId}/</code> directly,
          then run <code style={{ fontFamily: 'var(--nt-font-mono)', fontSize: 12 }}>req import {modId}</code> to update the lock file.
        </div>
        <div style={{ fontSize: 12, color: 'var(--nt-subtle-text)' }}>
          Click an individual requirement below the module group to view its details.
        </div>
      </div>
    );
  }
  if (selectedType === 'requirement') return <RequirementEditor key={selectedUid} uid={selectedUid} />;
  if (selectedType === 'principle')   return <PrincipleEditor key={selectedUid} uid={selectedUid} />;
  if (selectedType === 'tbd' || selectedType === 'decision') return <DecisionEditor key={selectedUid} uid={selectedUid} />;
  return <EditorEmpty />;
}
