/**
 * Insight.jsx -- Panels for overview, roadmap, decisions, modules, change sets, inbox and saved queries
 * (ENH-03/06/08, UI-05/06/09, FEAT-01/02/08/09/10/11/12), plus the per-item section used in the editor.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useApp, useCan } from '../AppContext';
import { RoadmapBoard } from './Views';
import { labelOf } from '../labels';
import { api } from '../api';
import { mayLeave } from '../unsaved';
import { useProductScope } from './ProductScope';
import { askText } from './TextPrompt';
import { Panel } from './Advanced/Panel';
import { Dialog } from './Dialog';
import { ItemPicker } from './ItemPicker';
import { familyTypes } from '../createItem';
import { confirmAction } from '../kit';
import './Insight.css';

const readText = (file) => (file.text ? file.text() : new Promise((resolve, reject) => {
  const r = new FileReader(); r.onload = () => resolve(String(r.result)); r.onerror = () => reject(r.error); r.readAsText(file);
}));

export const pct = (n) => `${Math.round(Number(n) || 0)}%`;

export function Bar({ value, label }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className="ins-bar" role="progressbar" aria-valuenow={Math.round(v)} aria-valuemin={0} aria-valuemax={100}
      aria-label={label || 'progress'}>
      <span style={{ width: `${v}%` }} />
    </div>
  );
}

export function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const reload = useCallback(() => {
    setState(s => ({ ...s, loading: true, error: null }));
    fn().then(data => setState({ data, error: null, loading: false }),
      error => setState({ data: null, error: error.message, loading: false }));
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { reload(); }, [reload]);
  return { ...state, reload };
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="ins-tabs" role="tablist">
      {tabs.map(([id, label]) => (
        <button key={id} role="tab" aria-selected={value === id} className="ins-tab" onClick={() => onChange(id)}>{label}</button>
      ))}
    </div>
  );
}

export function Status({ loading, error }) {
  if (loading) return <div className="panel-loading"><div className="nt-spinner" /></div>;
  if (error) return <div className="ins-error" role="alert">{error}</div>;
  return null;
}

const Stat = ({ label, value }) => (
  <div className="ins-stat"><div className="ins-stat-value">{value}</div><div className="ins-stat-label">{label}</div></div>
);

// ---------------------------------------------------------------------------
// Overview, release gate, trend and health (ENH-03, FEAT-01, FEAT-12, FEAT-11)
// ---------------------------------------------------------------------------
const VIEW_TITLES = { overview: 'Overview', gate: 'Release gate', trend: 'Trend', coverage: 'Coverage by type',
  health: 'Health', tests: 'Test results' };

/** One Insights view (#394): each appears once, as its own tab of the Insights page. */
export function OverviewPanel({ onClose, view = 'overview' }) {
  const { state, dispatch } = useApp();
  const product = state.activeProduct?.id;
  const productTitle = state.activeProduct?.title || product;
  const tab = view;
  const overview = useLoad(() => (['overview', 'gate'].includes(view) ? api.overview(product) : Promise.resolve(null)), [product, view]);
  const gate = useLoad(() => (view === 'gate' ? api.gate(product) : Promise.resolve(null)), [product, view]);
  const trend = useLoad(() => (view === 'trend' ? api.trend() : Promise.resolve(null)), [view]);
  const doctor = useLoad(() => (view === 'health' ? api.doctor() : Promise.resolve(null)), [view]);
  const open = (uid) => { dispatch({ type: 'SELECT', uid, artefactType: 'requirement' }); onClose(); };
  const types = Object.keys(state.hierarchy?.types || {});
  const scope = useProductScope();
  const [pair, setPair] = useState({ source: types[0] || 'stakeholder_need', target: types[1] || 'functional' });
  const coverage = useLoad(() => (view === 'coverage' ? api.traceability.coverage(pair.source, pair.target, scope.product) : Promise.resolve(null)), [pair.source, pair.target, view, scope.product]);
  const [ingest, setIngest] = useState(null);
  const upload = async (e) => {
    const file = e.target.files?.[0]; if (!file) return;
    try { setIngest(await api.testResults(await readText(file))); overview.reload(); } catch (err) { setIngest({ error: err.message }); }
  };

  return (
    <Panel title={`${VIEW_TITLES[view] || 'Overview'}${productTitle && ['overview', 'gate'].includes(view) ? `: ${productTitle}` : ''}`} onClose={onClose} width={600}>
      {tab === 'overview' && <>
        <Status {...overview} />
        {overview.data && <>
          <div className="ins-grid">
            <Stat label="Requirements" value={overview.data.counts.requirements} />
            <Stat label="Pending decisions" value={overview.data.counts.open_tbds} />
            <Stat label="Decisions" value={overview.data.counts.decisions} />
            <Stat label="Modules" value={overview.data.counts.modules} />
            <Stat label="Validation errors" value={overview.data.validation.errors} />
            <Stat label="Warnings" value={overview.data.validation.warnings} />
          </div>
          {[['approved', 'Approved'], ['verified', 'Verified'], ['traced', 'Traced']].map(([k, label]) => (
            <div className="ins-row" key={k}>
              <span style={{ width: 70 }}>{label}</span><div className="grow"><Bar value={overview.data.percentages[k]} label={label} /></div>
              <span>{pct(overview.data.percentages[k])}</span>
            </div>
          ))}
          <h4>By status</h4>
          {Object.entries(overview.data.by_status).map(([s, n]) => (
            <div className="ins-row" key={s}><span className="grow">{labelOf.status(s, null, state.hierarchy)}</span><span>{n}</span></div>
          ))}
        </>}
      </>}
      {tab === 'gate' && <>
        <div className="ins-muted" role="note">
          Judges {productTitle ? <b>{productTitle}</b> : 'the whole repository'} as it is now (the working copy, not a baseline).
          {overview.data?.baselines?.length > 0 && <> Latest baseline: <span className="mono">{overview.data.baselines[overview.data.baselines.length - 1].replace('baseline/', '')}</span>.</>}
        </div>
        <Status {...gate} />
        {gate.data && (gate.data.ready
          ? <div className="ins-pill green" role="status">Ready: no policy findings</div>
          : <>
              <div className="ins-pill red" role="status">{gate.data.count} finding(s) block the release</div>
              {gate.data.findings.map((f, i) => (
                <div key={i} className="ins-row ins-clickable" title={f.uid ? undefined : 'Open the commit dialog'}
                  onClick={() => (f.uid ? open(f.uid) : window.dispatchEvent(new Event('groma:commit')))}>
                  <span className="ins-pill red">{labelOf.gateCode(f.code)}</span><span className="mono">{f.id}</span>
                  <span className="grow">{f.title && <b>{f.title}: </b>}{f.message}</span>
                </div>
              ))}
            </>)}
        {gate.data?.checks && <>
          <h4>What was checked</h4>
          <ul className="gate-checks" aria-label="What was checked">
            {gate.data.checks.map(c => (
              <li key={c.code} className="ins-row">
                <span className={`ins-pill ${!c.required ? '' : c.count ? 'red' : 'green'}`}>{!c.required ? 'Not required' : c.count ? `${c.count} found` : 'Passed'}</span>
                <span className="grow">{c.label}{c.detail && <span className="ins-muted"> ({c.detail.replace(/ \((not )?required\)$/, '')})</span>}</span>
              </li>))}
          </ul>
          <div className="ins-muted">The gate does not require approval or verification unless the repository's settings say so
            (<span className="mono">gate.require_approved</span> and <span className="mono">gate.require_verified</span> in config.yaml).</div>
        </>}
      </>}
      {tab === 'trend' && <>
        <h4>Trend over baselines</h4>
        <Status {...trend} />
        {trend.data && !trend.data.points.length && <div className="ins-muted">No baselines yet. Create baselines to see how the figures change.</div>}
        {trend.data?.points.length > 0 && (
          <table style={{ width: '100%', fontSize: 12 }}>
            <thead><tr><th align="left">Baseline</th><th>Requirements</th><th>Approved</th><th>Verified</th><th>Traced</th><th>Pending decisions</th><th>Churn</th></tr></thead>
            <tbody>{trend.data.points.map(p => (
              <tr key={p.baseline}>
                <td className="mono">{p.baseline}</td><td align="center">{p.requirements}</td><td align="center">{pct(p.approved_pct)}</td>
                <td align="center">{pct(p.verified_pct)}</td><td align="center">{pct(p.traced_pct)}</td><td align="center">{p.open_tbds}</td>
                <td align="center">+{p.churn.added} -{p.churn.removed} ~{p.churn.changed}</td>
              </tr>))}</tbody>
          </table>
        )}
        <p><a href={api.snapshotUrl()} download>Download stakeholder snapshot (zip)</a></p>
      </>}
      {tab === 'coverage' && <>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          {['source', 'target'].map(k => (
            <label key={k} style={{ fontSize: 12 }}>{k === 'source' ? 'Source type' : 'Target type'}{' '}
              <select className="nt-select" aria-label={k === 'source' ? 'Source type' : 'Target type'} value={pair[k]}
                onChange={e => setPair(p => ({ ...p, [k]: e.target.value }))}>
                {[...new Set([...types, pair[k]])].map(t => <option key={t} value={t}>{labelOf.type(t, state.hierarchy)}</option>)}</select></label>))}
          {scope.control}
        </div>
        <Status {...coverage} />
        {coverage.data && <>
          <div className="ins-row"><span className="grow">{coverage.data.covered_sources} of {coverage.data.total_sources} {labelOf.type(coverage.data.source_type, state.hierarchy)} items have a {labelOf.type(coverage.data.target_type, state.hierarchy)}</span>
            <div style={{ width: 80 }}><Bar value={coverage.data.coverage_pct} label="Coverage" /></div><span>{pct(coverage.data.coverage_pct)}</span></div>
          {coverage.data.matrix.map(r => (
            <div key={r.source.uid} className="ins-row ins-clickable" onClick={() => open(r.source.uid)}>
              <span className="mono">{r.source.id}</span><span className="grow" title={r.source.title}>{r.source.title}</span>
              {r.targets.length ? <span className="ins-pill green">{r.targets.map(t => t.id).join(', ')}</span> : <span className="ins-pill red">not covered</span>}
            </div>))}
        </>}
      </>}
      {tab === 'health' && <>
        <IntegrityCheck onOpen={open} />
        <h4>Repository checks</h4>
        <Status {...doctor} />
        {doctor.data && (doctor.data.checks.length === 0
          ? <div className="ins-pill green" role="status">No problems found</div>
          : doctor.data.checks.map((c, i) => (
              <div className="ins-row" key={i}><span className={`ins-pill ${c.level === 'error' ? 'red' : 'amber'}`}>{c.level}</span>
                <span className="grow" title={c.message}>{c.message}</span></div>)))}
      </>}
      {tab === 'tests' && <>
        <div className="ins-muted">Upload JUnit XML from CI. A test whose name or class contains a requirement id (for example FR-042) sets that requirement's verification status.</div>
        <input type="file" accept=".xml,application/xml,text/xml" aria-label="JUnit XML file" onChange={upload} />
        {ingest?.error && <div className="ins-error" role="alert">{ingest.error}</div>}
        {ingest && !ingest.error && <div role="status">
          <div>{ingest.tests} test(s): {ingest.updated.length} requirement(s) updated, {ingest.unmatched_tests.length} matched no requirement</div>
          {ingest.updated.map(u => <div key={u.uid} className="ins-row"><span className="mono">{u.id}</span><span className={`ins-pill ${u.status === 'passed' ? 'green' : 'red'}`}>{u.status}</span></div>)}
        </div>}
      </>}
    </Panel>
  );
}

/** Insights > Health: compare every item's stored content hash with its content (``req verify``, #392). */
function IntegrityCheck({ onOpen }) {
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);
  const run = async () => {
    setRunning(true);
    try { setResult(await api.integrity()); } catch (err) { setResult({ error: err.message }); } finally { setRunning(false); }
  };
  return (
    <div className="ins-integrity">
      <div className="ins-row">
        <span className="grow ins-muted">A changed hash means a file was edited outside Groma, so its approval no longer proves what it says.</span>
        <button className="nt-btn" onClick={run} disabled={running}>{running ? 'Checking...' : 'Verify content hashes'}</button>
      </div>
      {result?.error && <div className="ins-error" role="alert">{result.error}</div>}
      {result && !result.error && (result.ok
        ? <div className="ins-pill green" role="status">All {result.checked} content hashes match</div>
        : <div role="status">
            <div className="ins-pill red">{result.mismatches.length} of {result.checked} items changed outside Groma</div>
            {result.mismatches.map(m => (
              <div key={m.uid} className={`ins-row ${m.kind === 'requirement' ? 'ins-clickable' : ''}`}
                onClick={() => m.kind === 'requirement' && onOpen(m.uid)}>
                <span className="ins-pill">{m.kind}</span><span className="mono">{m.id}</span>
                <span className="grow" title={`stored ${m.stored}\ncomputed ${m.computed}`}>{m.title}</span>
              </div>))}
          </div>)}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Roadmap: Theme > Initiative > Epic (MOD-10, ENH-06)
// ---------------------------------------------------------------------------
const HEALTH = { green: 'green', amber: 'amber', red: 'red', grey: '' };

const HEALTH_LABEL = { green: 'Done', amber: 'In progress', red: 'Needs attention', grey: 'Not planned' };

function RoadmapNode({ node, depth, onOpen }) {
  const { state } = useApp();
  return (
    <>
      <div className="ins-row ins-clickable" style={{ paddingLeft: depth * 16 }} onClick={() => onOpen(node.uid)}>
        <span className="ins-pill">{labelOf.type(node.req_type, state.hierarchy)}</span>
        <span className="mono">{node.id}</span>
        <span className="grow" title={node.title}>{node.title}</span>
        {node.target_release && <span className="ins-pill">{node.target_release}</span>}
        <span className="ins-pill">{labelOf.status(node.status, node.req_type, state.hierarchy)}</span>
        <span style={{ width: 70 }} title={labelOf.progress(node)}><Bar value={node.progress_pct} label={`${node.id} progress`} /></span>
        <span style={{ width: 34, textAlign: 'right' }} title={labelOf.progress(node)}>{pct(node.progress_pct)}</span>
        <span className={`ins-pill ${HEALTH[node.health] || ''}`} title={node.health_reason || ''}>{HEALTH_LABEL[node.health] || labelOf.plain(node.health)}</span>
      </div>
      {node.children.map(c => <RoadmapNode key={c.uid} node={c} depth={depth + 1} onOpen={onOpen} />)}
    </>
  );
}

export function RoadmapPanel({ onClose }) {
  const { state, dispatch } = useApp();
  const can = useCan();
  const [mode, setMode] = useState('list');
  const road = useLoad(() => api.roadmap(state.activeProduct?.id), [state.activeProduct?.id]);
  const open = (uid) => { dispatch({ type: 'SELECT', uid, artefactType: 'requirement' }); onClose(); };
  return (
    <Panel title="Roadmap" onClose={onClose} width={mode === 'board' ? 1000 : 720}>
      <Tabs tabs={[['list', 'List'], ['board', 'Board']]} value={mode} onChange={setMode} />
      {mode === 'board' && <RoadmapBoard open={open} canEdit={can('write')} />}
      {mode === 'list' && <>
        <Status {...road} />
        {road.data && !road.data.length && <div className="ins-muted">No themes, initiatives or epics yet.</div>}
        {road.data?.map(n => <RoadmapNode key={n.uid} node={n} depth={0} onOpen={open} />)}
      </>}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Modules: detail, verification, consumers, versions, pinning (UI-05, ENH-08, FEAT-08)
// ---------------------------------------------------------------------------
function ModuleDetail({ id, onChanged }) {
  const { state, dispatch, toast } = useApp();
  const can = useCan();
  const [form, setForm] = useState(null);      // 'new' | 'move'
  const detail = useLoad(() => api.modules.get(id), [id]);
  const consumers = useLoad(() => api.modules.consumers(id), [id]);
  const [verify, setVerify] = useState({});
  const [preview, setPreview] = useState(null);
  const [ref, setRef] = useState('');
  const run = async (fn, ok) => {
    try { const r = await fn(); if (ok) toast(ok, 'success'); detail.reload(); consumers.reload(); onChanged?.(); return r; }
    catch (err) { toast(err.message, 'error'); }
  };
  const put = async (body, ok) => {
    if (!await mayLeave()) return;
    if (await run(() => api.modules.addRequirements(id, body), ok)) { setForm(null); window.dispatchEvent(new Event('groma:tree-changed')); }
  };
  const verifyAll = async () => {
    const out = {};
    for (const c of consumers.data || []) {
      try { out[c.product] = await api.modules.verifyFor(id, c.product); } catch (err) { out[c.product] = { error: err.message }; }
    }
    setVerify(out);
  };
  const m = detail.data?.manifest;
  const product = state.activeProduct?.id;
  return (
    <div>
      <Status {...detail} />
      {m && <>
        <h3>{m.title} <span className="mono">v{m.version}</span></h3>
        <div className="ins-muted">{m.content?.description}</div>
        <div className="ins-muted">Requirements: {detail.data.requirements.length}{m.git_remote ? ` | Remote: ${m.git_remote} @ ${m.git_ref || 'main'}` : ''}{m.pinned_commit ? ` (${m.pinned_commit.slice(0, 8)})` : ''}</div>
        {can('manage_modules') && !m.git_remote && <div className="ins-toolbar">
          <button className="nt-btn nt-btn-primary" onClick={() => setForm('new')}>+ New requirement</button>
          <button className="nt-btn" onClick={() => setForm('move')}>Move requirements here</button></div>}
        {form === 'new' && <NewModuleRequirement onClose={() => setForm(null)} onCreate={body => put(body, 'Requirement added')} />}
        {form === 'move' && <MoveHere title={m.title} onClose={() => setForm(null)} onMove={uids => put({ uids }, 'Moved')} />}
        {detail.data.requirements.map(r => (
          <div key={r.uid} className="ins-row ins-clickable" onClick={() => dispatch({ type: 'SELECT', uid: r.uid, artefactType: 'requirement' })}>
            <span className="mono">{r.id}</span><span className="grow" title={r.title}>{r.title}</span></div>))}
        <h4>Used by</h4>
        {consumers.data?.length ? consumers.data.map(c => (
          <div className="ins-row" key={c.product}><span className="grow">{c.title}</span>
            <span className="ins-pill">locked {c.locked_version || 'not yet'}</span>
            {verify[c.product] && (verify[c.product].error || verify[c.product].verified === false
              ? <span className="ins-pill red" role="alert">verification failed</span> : <span className="ins-pill green">verified</span>)}
          </div>)) : <div className="ins-muted">No product includes this module.</div>}
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', margin: '8px 0' }}>
          <button className="nt-btn" onClick={verifyAll} disabled={!consumers.data?.length}>Verify</button>
          {product && <button className="nt-btn" onClick={() => run(() => api.modules.importInto(id, product), 'Imported and locked')}>Import into {product}</button>}
          {['patch', 'minor', 'major'].map(inc => (
            <button key={inc} className="nt-btn nt-btn-ghost" onClick={() => run(() => api.modules.version(id, { increment: inc }), `Version bumped (${inc})`)}>Bump {inc}</button>))}
          <button className="nt-btn nt-btn-ghost" onClick={async () => { const n = await askText('Id for the copy', { title: `Clone ${m.title}`, okLabel: 'Clone', hint: 'Lower-case letters, digits and dashes. It names the folder and cannot be changed later.' }); if (n) run(() => api.modules.clone(id, n), 'Module cloned'); }}>Clone</button>
        </div>
        {m.git_remote && <>
          <h4>Remote</h4>
          <div style={{ display: 'flex', gap: 6 }}>
            <input className="nt-input" aria-label="Ref" placeholder="tag, branch or commit" value={ref} onChange={e => setRef(e.target.value)} />
            <button className="nt-btn" disabled={!ref.trim()} onClick={async () => { try { setPreview(await api.modules.updatePreview(id, ref.trim())); } catch (err) { toast(err.message, 'error'); } }}>Preview update</button>
            <button className="nt-btn" disabled={!ref.trim()} onClick={() => run(() => api.modules.pin(id, ref.trim()), `Pinned to ${ref.trim()}`)}>Pin</button>
            <button className="nt-btn" onClick={() => run(() => api.modules.fetchRemote(id), 'Fetched')}>Fetch</button>
          </div>
          {preview && <div role="region" aria-label="Update preview">
            {['added', 'removed', 'changed'].map(k => (
              <div key={k} className="ins-muted">{k}: {preview[k].length ? preview[k].join(', ') : 'none'}</div>))}
            <div className="ins-muted">Affects {preview.consumers.length} product(s)</div>
          </div>}
        </>}
      </>}
    </div>
  );
}

const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');

function NewModule({ onClose, onCreated }) {
  const { toast } = useApp();
  const [title, setTitle] = useState('');
  const [id, setId] = useState(null);      // null: follows the title until it is typed
  const shown = id ?? slug(title);
  const create = async (e) => {
    e.preventDefault();
    if (!title.trim() || !shown) return;
    try { await api.modules.create({ id: shown, title: title.trim() }); onCreated(shown); } catch (err) { toast(err.message, 'error'); }
  };
  return (
    <Dialog title="New module" width={460} onClose={onClose} footer={<>
      <button type="button" className="nt-btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="new-module" className="nt-btn nt-btn-primary" disabled={!title.trim() || !shown}>Create</button>
    </>}>
      <form id="new-module" className="new-item-form" onSubmit={create}>
        <p className="text-muted">A module is a set of requirements that several products can share. It has its own version.</p>
        <label className="field-group"><span className="field-label">Title</span>
          <input data-autofocus className="nt-input" value={title} onChange={e => setTitle(e.target.value)} placeholder="Power management" /></label>
        <label className="field-group"><span className="field-label">Id</span>
          <input className="nt-input mono" value={shown} onChange={e => setId(e.target.value)} placeholder="power-management" />
          <span className="text-muted" style={{ fontSize: 12 }}>Names the module's folder. It cannot be changed later.</span></label>
      </form>
    </Dialog>
  );
}

/** A new requirement in a module. A module's items open read-only, so the statement is asked for here (#443). */
function NewModuleRequirement({ onClose, onCreate }) {
  const { state } = useApp();
  const types = familyTypes(state.hierarchy, 'requirement');
  const [f, setF] = useState({ title: '', req_type: types.includes('functional') || !types.length ? 'functional' : types[0], description: '' });
  const set = (k) => (e) => setF(p => ({ ...p, [k]: e.target.value }));
  const ready = f.title.trim() && f.description.trim();
  return (
    <Dialog title="New requirement in this module" width={520} onClose={onClose} footer={<>
      <button type="button" className="nt-btn" onClick={onClose}>Cancel</button>
      <button type="submit" form="new-module-req" className="nt-btn nt-btn-primary" disabled={!ready}>Create</button>
    </>}>
      <form id="new-module-req" className="new-item-form" onSubmit={e => { e.preventDefault(); if (ready) onCreate({ title: f.title.trim(), req_type: f.req_type, content: { description: f.description.trim() } }); }}>
        <label className="field-group"><span className="field-label">Type</span>
          <select className="nt-select" value={f.req_type} onChange={set('req_type')}>
            {(types.length ? types : ['functional']).map(x => <option key={x} value={x}>{labelOf.type(x, state.hierarchy)}</option>)}</select></label>
        <label className="field-group"><span className="field-label">Title</span>
          <input data-autofocus className="nt-input" value={f.title} onChange={set('title')} /></label>
        <label className="field-group"><span className="field-label">Statement</span>
          <textarea className="nt-textarea" rows={4} value={f.description} onChange={set('description')} placeholder="The system shall..." /></label>
      </form>
    </Dialog>
  );
}

function MoveHere({ title, onClose, onMove }) {
  const [picked, setPicked] = useState([]);
  return (
    <Dialog title={`Move requirements to ${title}`} width={520} onClose={onClose} footer={<>
      <button type="button" className="nt-btn" onClick={onClose}>Cancel</button>
      <button type="button" className="nt-btn nt-btn-primary" disabled={!picked.length} onClick={() => onMove(picked.map(p => p.uid))}>Move {picked.length || ''}</button>
    </>}>
      <p className="text-muted">Anything under a requirement moves with it. Products that show them include this module from now on,
        and they open read-only there.</p>
      <div className="field-group"><label className="field-label" htmlFor="move-here">Requirement</label>
        <ItemPicker id="move-here" value={null} family="requirement" accept={h => !picked.some(p => p.uid === h.uid)}
          onChange={p => p && setPicked(l => [...l, p])} /></div>
      {picked.map(p => <div key={p.uid} className="ins-row"><span className="mono">{p.id}</span><span className="grow">{p.title}</span>
        <button type="button" className="nt-btn nt-btn-ghost" aria-label={`Leave out ${p.id}`} onClick={() => setPicked(l => l.filter(x => x.uid !== p.uid))}>✕</button></div>)}
    </Dialog>
  );
}

export function ModulesPanel({ onClose }) {
  const { toast } = useApp();
  const list = useLoad(() => api.modules.list(), []);
  const [sel, setSel] = useState(null);
  const [creating, setCreating] = useState(false);
  return (
    <Panel title="Modules" onClose={onClose} width={640}>
      {sel ? <>
        <button className="nt-btn nt-btn-ghost" onClick={() => setSel(null)}>Back to modules</button>
        <ModuleDetail id={sel} onChanged={list.reload} />
      </> : <>
        <div className="ins-toolbar"><button className="nt-btn nt-btn-primary" onClick={() => setCreating(true)}>+ New module</button></div>
        {creating && <NewModule onClose={() => setCreating(false)} onCreated={(id) => { setCreating(false); toast('Module created', 'success'); list.reload(); setSel(id); }} />}
        <Status {...list} />
        {list.data?.map(m => (
          <div className="ins-row ins-clickable" key={m.id} onClick={() => setSel(m.id)}>
            <span className="mono">{m.id}</span><span className="grow">{m.title}</span><span className="ins-pill">v{m.version}</span>
          </div>))}
        {list.data && !list.data.length && <div className="ins-muted">No modules yet.</div>}
      </>}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Change sets (FEAT-02)
// ---------------------------------------------------------------------------
export function ChangeSetsPanel({ onClose }) {
  const { toast } = useApp();
  const can = useCan();
  const list = useLoad(() => api.changesets.list(), []);
  const [diff, setDiff] = useState(null);
  const [refused, setRefused] = useState(null);     // a refusal stays on the page, where it can be acted on (#420)
  const guard = async (fn, ok) => {
    if (!await mayLeave()) return;
    setRefused(null);
    try { await fn(); if (ok) toast(ok, 'success'); list.reload(); window.dispatchEvent(new Event('groma:tree-changed')); }
    catch (err) { setRefused(err.message); }
  };
  const review = async (name) => { try { setDiff(await api.changesets.diff(name)); } catch (e) { toast(e.message, 'error'); } };
  const here = list.data?.find?.(c => c.current)?.name;
  useEffect(() => { if (here) review(here); }, [here]);      // the one you are on opens at its review
  const create = async () => {
    const n = await askText('Name', { title: 'Start a change set', okLabel: 'Start', placeholder: 'e.g. ECR-12 battery life',
      hint: 'Your edits go to a branch of their own until you merge it. Spaces become dashes.' });
    if (n) guard(() => api.changesets.create(n), 'Change set started');
  };
  const merge = async (name) => {
    const who = await askText('Reviewed by', { title: `Merge ${name}`, okLabel: 'Merge', hint: 'The name of the person who checked these changes. It is recorded with the merge.' });
    if (who) guard(async () => { await api.changesets.merge(name, who); setDiff(null); }, 'Merged');
  };
  const remove = async (name) => {
    if (!await confirmAction({ title: `Delete ${name}?`, confirm: 'Delete', danger: true, body: 'Its changes are merged, so only the branch goes.' })) return;
    guard(async () => { await api.changesets.delete(name); setDiff(null); }, `${name} deleted`);
  };
  return (
    <Panel title="Change sets" onClose={onClose} width={640}>
      <div className="ins-toolbar"><button className="nt-btn nt-btn-primary" onClick={create}>+ Start change set</button></div>
      {refused && <div className="ins-error" role="alert">{refused}
        {/uncommitted|^Commit or discard/i.test(refused) && <> <button className="nt-btn" onClick={() => window.dispatchEvent(new Event('groma:commit'))}>Commit changes</button></>}</div>}
      <Status {...list} />
      {list.data && !list.data.length && <div className="ins-muted">No change sets. Start one to group edits on a branch and review them before merging.</div>}
      {list.data?.map(c => (
        <div className="ins-row" key={c.name}>
          <span className="mono grow">{c.name}</span><span className="ins-pill">base {c.base}</span>
          {c.current && <span className="ins-pill green">current</span>}
          {c.merged && <span className="ins-pill green">merged</span>}
          <button className="nt-btn nt-btn-ghost" onClick={() => review(c.name)}>Review</button>
          {!c.current && <button className="nt-btn nt-btn-ghost" onClick={() => guard(() => api.changesets.switchTo(c.branch), 'Switched')}>Switch</button>}
          {!c.merged && <button className="nt-btn nt-btn-ghost" onClick={() => merge(c.name)}>Merge</button>}
          {c.merged && !c.current && can('manage_repo') && <button className="nt-btn nt-btn-ghost" onClick={() => remove(c.name)}>Delete</button>}
        </div>))}
      {diff && <div role="region" aria-label="Change set diff">
        <h4>{diff.name}: {diff.summary.added} added, {diff.summary.removed} removed, {diff.summary.modified} modified</h4>
        {diff.added.map(i => <div key={i.path} className="ins-row"><span className="ins-pill green">added</span>{i.id} {i.title}</div>)}
        {diff.removed.map(i => <div key={i.path} className="ins-row"><span className="ins-pill red">removed</span>{i.id} {i.title}</div>)}
        {diff.modified.map(i => (
          <div key={i.path}><div className="ins-row"><span className="ins-pill amber">changed</span>{i.id} {i.title}</div>
            {i.fields.map(f => <div key={f.field} className="ins-muted ins-indent"><b>{f.field}</b>: {JSON.stringify(f.old)} to {JSON.stringify(f.new)}</div>)}</div>))}
      </div>}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Inbox: notifications, review requests and preferences (FEAT-04, FEAT-10)
// ---------------------------------------------------------------------------
const NOTIFY_EVENTS = ['mention', 'review_requested', 'status_changed', 'decision_accepted'];

export function InboxPanel({ onClose }) {
  const { state, dispatch, toast } = useApp();
  const user = state.enums?._current_user || localStorage.getItem('groma:username') || 'user';
  const inbox = useLoad(() => api.notifications.list(user), [user]);
  const reviews = useLoad(() => api.reviews(user), [user]);
  const prefs = useLoad(() => api.notifications.prefs(user), [user]);
  const open = (uid) => { dispatch({ type: 'SELECT', uid, artefactType: 'requirement' }); onClose(); };
  const toggle = async (ev) => {
    const cur = prefs.data.events;
    const events = cur.includes(ev) ? cur.filter(e => e !== ev) : [...cur, ev];
    try { await api.notifications.setPrefs(user, { events, muted: prefs.data.muted }); prefs.reload(); } catch (err) { toast(err.message, 'error'); }
  };
  return (
    <Panel title={`Inbox: ${user}`} onClose={onClose} width={560}>
      <h4>Review requests</h4>
      <Status {...reviews} />
      {reviews.data && !reviews.data.length && <div className="ins-muted">Nothing waiting for your review.</div>}
      {reviews.data?.map(r => (
        <div key={r.id} className="ins-row ins-clickable" onClick={() => open(r.uid)}>
          <span className="grow">{r.uid.slice(0, 8)} requested by {r.requested_by}</span>
          <span className={`ins-pill ${r.status === 'stale' ? 'amber' : ''}`}>{r.status === 'stale' ? 'changed since requested' : r.status}</span>
        </div>))}
      <h4>Notifications</h4>
      <Status {...inbox} />
      {inbox.data && !inbox.data.length && <div className="ins-muted">No notifications.</div>}
      {inbox.data?.map(n => (
        <div key={n.id} className="ins-row ins-clickable" style={{ fontWeight: n.read ? 400 : 700 }}
          onClick={async () => { await api.notifications.read(n.id, user).catch(() => {}); open(n.uid); }}>
          <span className="grow">{n.text}</span><span className="ins-muted">{n.at?.slice(0, 10)}</span>
        </div>))}
      <h4>Preferences</h4>
      {prefs.data && <>
        {NOTIFY_EVENTS.map(ev => (
          <label key={ev} style={{ display: 'block', fontSize: 12 }}>
            <input type="checkbox" checked={prefs.data.events.includes(ev)} onChange={() => toggle(ev)} /> {labelOf.plain(ev)}
          </label>))}
        <label style={{ display: 'block', fontSize: 12 }}>
          <input type="checkbox" checked={prefs.data.muted}
            onChange={async (e) => { await api.notifications.setPrefs(user, { events: prefs.data.events, muted: e.target.checked }).catch(err => toast(err.message, 'error')); prefs.reload(); }} /> Mute all
        </label>
      </>}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Query and saved views (FEAT-09, UI-09)
// ---------------------------------------------------------------------------
/** Ways to finish the word being typed: a field name, or a value of the field before the colon (#444). */
export function suggest(q, fields) {
  if (!fields || (q.match(/"/g) || []).length % 2) return [];
  const head = q.slice(0, q.lastIndexOf(' ') + 1), word = q.slice(head.length);
  const minus = word.startsWith('-') ? '-' : '', typed = word.slice(minus.length).toLowerCase();
  if (!typed) return [];
  const colon = typed.indexOf(':');
  const words = colon < 0 ? Object.keys(fields).map(f => `${f}:`)
    : (fields[Object.keys(fields).find(f => f.toLowerCase() === typed.slice(0, colon))] || [])
      .map(v => `${typed.slice(0, colon)}:${/\s/.test(v) ? `"${v}"` : v}`);
  return words.filter(w => w.toLowerCase().replace(/"/g, '').startsWith(typed)).slice(0, 20).map(w => head + minus + w);
}

export function QueryPanel({ onClose }) {
  const { state, dispatch, toast } = useApp();
  const scope = useProductScope();
  const [workToo, setWorkToo] = useState(false);      // the page sits under Requirements, so work items are asked for
  const fields = useLoad(() => Promise.resolve(api.queryFields?.()).catch(() => null), []);
  const [q, setQ] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const views = useLoad(() => api.filterPresets.list(), []);
  const run = async (text = q) => {
    setError(null);
    try { setResult(await api.query(text, { product: scope.product, family: workToo ? undefined : 'requirement' })); }
    catch (err) { setResult(null); setError(err.message); }
  };
  const ran = useRef(false);
  useEffect(() => { if (ran.current) run(); ran.current = true; }, [scope.product, workToo]);
  // A saved view finds everything it asks for, work items included ("Open defects"); ticking the box runs it.
  const openView = (text) => {
    setQ(text);
    if (workToo) run(text); else setWorkToo(true);
  };
  const save = async () => {
    const label = await askText('Name', { title: 'Save this view', hint: 'Views are kept in the repository, so everyone sees them.', okLabel: 'Save view' }); if (!label) return;
    const id = label.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'view';
    try { await api.filterPresets.save(id, { label, query: q }); views.reload(); } catch (err) { toast(err.message, 'error'); }
  };
  return (
    <Panel title="Query and saved views" onClose={onClose} width={560}>
      <div style={{ display: 'flex', gap: 6 }}>
        <input className="nt-input" aria-label="Query" style={{ flex: 1 }} placeholder="status:approved type:safety no:verification" value={q} list="query-suggestions" autoComplete="off"
          onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && run()} />
        <button className="nt-btn nt-btn-primary" onClick={() => run()}>Run</button>
        <datalist id="query-suggestions">{suggest(q, fields.data).map(s => <option key={s} value={s} />)}</datalist>
        <button className="nt-btn" onClick={save} disabled={!q.trim()}>Save view</button>
      </div>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center', flexWrap: 'wrap', margin: '6px 0' }}>
        {scope.control}
        <label><input type="checkbox" checked={workToo} onChange={e => setWorkToo(e.target.checked)} /> Include work items</label>
      </div>
      <div className="ins-muted">Words search titles. field:value filters, no:field finds empty ones, has:field set ones, a leading - negates. A field is suggested as you type it, and so are its values after the colon.</div>
      {error && <div className="ins-error" role="alert">{error}</div>}
      {result && <>
        <h4>{result.count} match(es)</h4>
        {!result.count && !workToo && <div className="ins-muted">No requirement matches. Work items are left out: tick Include work items to search them too.</div>}
        {result.results.map(r => (
          <div className="ins-row ins-clickable" key={r.uid}
            onClick={() => { dispatch({ type: 'SELECT', uid: r.uid, artefactType: 'requirement' }); onClose(); }}>
            <span className="mono">{r.id}</span><span className="grow">{r.title}</span><span className="ins-pill">{labelOf.status(r.status, r.req_type, state.hierarchy)}</span>
          </div>))}
      </>}
      <h4>Saved views</h4>
      {views.data && !views.data.length && <div className="ins-muted">None saved. Views are kept in the repository, so everyone sees them.</div>}
      {views.data?.map(v => (
        <div className="ins-row" key={v.id}>
          <button className="nt-btn nt-btn-ghost grow" style={{ justifyContent: 'flex-start', textAlign: 'left' }} onClick={() => openView(v.query || '')}>{v.label}</button>
          <span className="mono ins-muted">{v.query}</span>
          <button className="nt-btn nt-btn-ghost" aria-label={`Delete ${v.label}`} onClick={async () => { await api.filterPresets.delete(v.id).catch(e => toast(e.message, 'error')); views.reload(); }}>✕</button>
        </div>))}
    </Panel>
  );
}
