/**
 * ItemInsight.jsx -- Per-requirement traceability, lifecycle, progress, quality and reviews
 * (ENH-01/02/05, FEAT-04/06, UI-07), and the editor/git/version status strip (UI-08).
 */

import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import { labelOf } from '../labels';
import { approvalStale, resolveWorkflow } from '../workflow';
import { Bar, pct } from './Insight';
import './Insight.css';

/** Where the item's changes are: in the editor, on disk, staged or committed (UI-08). */
export function StatusStrip({ uid, isDirty, version }) {
  const { state } = useApp();
  const [git, setGit] = useState(null);
  useEffect(() => {
    let live = true;
    api.git.status().then(s => live && setGit(s)).catch(() => live && setGit(null));
    return () => { live = false; };
  }, [uid, isDirty, state._lastCommit]);

  // The server says which items differ from the last commit (#383): a new file is "not yet committed".
  const entry = (git?.items || []).find(i => i.uid === uid);
  let gitState = 'unknown';
  if (git && Array.isArray(git.items)) gitState = entry ? entry.state : 'committed';
  const GIT_LABEL = { new: 'not yet committed', modified: 'changed since last commit', deleted: 'deleted, not yet committed', staged: 'staged', committed: 'committed', unknown: 'unknown' };
  const editor = isDirty ? 'modified' : 'saved';
  const pending = isDirty || ['new', 'modified', 'staged'].includes(gitState);
  return (
    <div className="ins-row" role="status" aria-label="Change status" style={{ gap: 14 }}>
      <span>Editor: <b className={`ins-pill ${isDirty ? 'amber' : 'green'}`}>{editor}</b></span>
      <span>Git: <b className={`ins-pill ${gitState === 'committed' ? 'green' : gitState === 'unknown' ? '' : 'amber'}`}>{GIT_LABEL[gitState] || gitState}</b></span>
      <span>Version: <b className="mono">v{version}</b>{pending && <span className="ins-muted">
        {gitState === 'new' ? ' (first version: kept when you commit)' : ' (saving keeps this version; the next one is set when you commit)'}</span>}</span>
    </div>
  );
}

/** One lifecycle per item (#375): the states of the item's own workflow, in order, with the current one marked,
 * and approval and verification as separate badges. */
function Lifecycle({ lc, draft }) {
  const { state } = useApp();
  const wfId = state.hierarchy?.types?.[draft?.req_type]?.workflow;
  const wf = wfId ? state.hierarchy?.workflows?.[wfId] : null;
  const states = (wf?.states || []).map(st => (typeof st === 'string' ? { id: st } : st)).filter(st => !st.terminal || st.id === draft?.status
    || ['done', 'approved', 'closed', 'fixed'].includes(st.id));
  const idx = states.findIndex(st => st.id === draft?.status);
  const approval = draft?.approval?.status;
  const verification = draft?.verification?.status;
  return (
    <>
      <div className="ins-strip" role="list" aria-label="Lifecycle">
        {states.map((st, i) => (
          <div key={st.id} role="listitem" className={`ins-step ${i < idx ? 'done' : ''} ${i === idx ? 'current' : ''}`}
            aria-current={i === idx ? 'step' : undefined}>{st.label || labelOf.plain(st.id)}</div>))}
      </div>
      <div className="ins-row">
        {approval && <span className={`ins-pill ${approval === 'approved' ? 'green' : ''}`}>{approval === 'approved' ? 'Approved' : `Approval: ${labelOf.plain(approval)}`}</span>}
        {verification && <span className={`ins-pill ${verification === 'passed' ? 'green' : ''}`}>{verification === 'passed' ? 'Verified' : `Verification: ${labelOf.plain(verification)}`}</span>}
      </div>
      {lc.blockers.length === 0
        ? <div className="ins-muted">Nothing blocks the next step.</div>
        : lc.blockers.map((b, i) => <div key={i} className="ins-row"><span className="ins-pill amber">{labelOf.plain(b.code)}</span><span className="grow">{b.message}</span></div>)}
    </>
  );
}

const Link = ({ r, onOpen }) => (
  <div className="ins-row ins-clickable" onClick={() => onOpen(r.uid)}>
    <span className="ins-pill">{r.relationship ? labelOf.link(r.relationship) : 'Child'}</span><span className="mono">{r.id}</span>
    <span className="grow" title={r.title}>{r.title}</span>
    {r.suspect && <span className="ins-pill amber">Suspect</span>}<span className="ins-pill">{labelOf.plain(r.status)}</span>
  </div>
);

const STRATEGIC = ['theme', 'initiative', 'epic'];

/** Roll-up for a Theme, Initiative or Epic (MOD-10). */
function StrategicSummary({ uid }) {
  const { state } = useApp();
  const [s, setS] = useState(null);
  useEffect(() => { let live = true; api.requirements.summary(uid).then(r => live && setS(r)).catch(() => {}); return () => { live = false; }; }, [uid]);
  if (!s) return null;
  return (
    <div role="region" aria-label="Summary">
      <h4>Summary</h4>
      <div className="ins-grid">
        <div className="ins-stat"><div className="ins-stat-value">{pct(s.progress_pct)}</div><div className="ins-stat-label">Complete</div></div>
        <div className="ins-stat"><div className="ins-stat-value">{s.descendants}</div><div className="ins-stat-label">Items below</div></div>
        <div className="ins-stat"><div className="ins-stat-value">{s.done_estimate}/{s.total_estimate}</div><div className="ins-stat-label">Estimate done</div></div>
        <div className="ins-stat"><div className="ins-stat-value">{s.open_tbds.length}</div><div className="ins-stat-label">Pending decisions</div></div>
        <div className="ins-stat"><div className="ins-stat-value">{s.validation.errors}/{s.validation.warnings}</div><div className="ins-stat-label">Errors / warnings</div></div>
      </div>
      {Object.entries(s.by_type).map(([t, counts]) => (
        <div className="ins-row" key={t}><span style={{ width: 80 }}>{labelOf.type(t, state.hierarchy)}</span>
          <span className="grow">{Object.entries(counts).map(([st, n]) => `${labelOf.status(st, t, state.hierarchy)} ${n}`).join(', ')}</span></div>))}
    </div>
  );
}

// GitHub issues, pull requests and commits that mention the item (from the GitHub webhook).
const DEV_STATE = { open: 'Open', draft: 'Draft', merged: 'Merged', closed: 'Closed' };
const DEV_ORDER = { open: 0, draft: 1, merged: 2, closed: 3 };

export function Development({ uid, refresh }) {
  const [links, setLinks] = useState(null);
  useEffect(() => {
    let live = true;
    Promise.all([
      api.requirements.githubLinks(uid).catch(() => []),
      api.requirements.commits(uid).catch(() => []),
    ]).then(([github, commits]) => live && setLinks({
      github: Array.isArray(github) ? github : [], commits: Array.isArray(commits) ? commits : [] }));
    return () => { live = false; };
  }, [uid, refresh]);
  if (!links) return null;
  const items = [...links.github].sort((a, b) =>
    (DEV_ORDER[a.state] ?? 9) - (DEV_ORDER[b.state] ?? 9) || String(b.updated_at).localeCompare(String(a.updated_at)));
  const total = items.length + links.commits.length;
  return (
    <section aria-label="Development">
      <h5>Development ({total})</h5>
      {total === 0 && <div className="ins-muted">No GitHub issue, pull request or commit mentions this item yet.</div>}
      <ul className="ins-dev-list">
        {items.map(l => (
          <li key={`${l.kind}:${l.repo}#${l.number}`} className="ins-dev-item">
            <span className={`ins-dev-state ins-dev-${l.state}`}>{l.kind === 'pull_request' ? 'PR' : 'Issue'} · {DEV_STATE[l.state] || l.state}</span>
            <a href={l.url} target="_blank" rel="noopener noreferrer" className="ins-dev-link">
              <span className="mono">{l.repo}#{l.number}</span> {l.title}
            </a>
          </li>
        ))}
        {links.commits.map(c => (
          <li key={`commit:${c.repo}:${c.sha}`} className="ins-dev-item">
            <span className="ins-dev-state ins-dev-commit">Commit</span>
            {c.url
              ? <a href={c.url} target="_blank" rel="noopener noreferrer" className="ins-dev-link">
                  <span className="mono">{c.sha}</span> {c.message}
                </a>
              : <span className="ins-dev-link"><span className="mono">{c.sha}</span> {c.message}</span>}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function ItemInsight({ uid, draft, version }) {
  const { state, dispatch, toast } = useApp();
  const [data, setData] = useState({});
  const [error, setError] = useState(null);
  const [findings, setFindings] = useState([]);
  const [similar, setSimilar] = useState([]);
  const [ignored, setIgnored] = useState([]);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let live = true;
    Promise.all([
      api.requirements.trace(uid), api.requirements.lifecycle(uid), api.requirements.progress(uid),
      api.requirements.impact(uid),
    ]).then(([trace, lifecycle, progress, impact]) => {
      if (live) { setData({ trace, lifecycle, progress, impact }); setError(null); }
    }).catch(e => live && setError(e.message));
    return () => { live = false; };
  }, [uid, tick, state._lastCommit]);

  // Advisory quality rules and similar items while the text changes (never blocks a save).
  const title = draft?.title ?? '';
  const description = draft?.content?.description ?? '';
  const criteria = (draft?.content?.acceptance_criteria || draft?.acceptance_criteria || []).length;
  useEffect(() => {
    const t = setTimeout(() => {
      api.qualityCheck({ title, description, acceptance_criteria: criteria }).then(r => setFindings(r.findings)).catch(() => {});
      api.suggestDuplicates({ title, description, exclude_uid: uid }).then(r => setSimilar(r.suggestions)).catch(() => {});
    }, 400);
    return () => clearTimeout(t);
  }, [title, description, criteria, uid]);

  const open = (target) => dispatch({ type: 'SELECT', uid: target, artefactType: 'requirement' });
  const act = async (fn, ok) => { try { await fn(); if (ok) toast(ok, 'success'); setTick(n => n + 1); } catch (e) { toast(e.message, 'error'); } };
  if (error) return <div className="ins-error" role="alert">{error}</div>;
  if (!data.trace) return <div className="panel-loading"><div className="nt-spinner" /></div>;
  const { trace, lifecycle, progress, impact } = data;
  const visibleSimilar = similar.filter(s => !ignored.includes(s.uid));

  return (
    <div>
      {STRATEGIC.includes(draft?.req_type) && <StrategicSummary uid={uid} />}
      <h4>Lifecycle</h4>
      <Lifecycle lc={lifecycle} draft={draft} />

      <h4>Traceability</h4>
      <div className="ins-muted">Gaps: {trace.gaps.length ? trace.gaps.map(labelOf.gap).join(', ') : 'none'} | children verified {pct(trace.coverage.children_verified_pct)}</div>
      <h5>Upstream ({trace.upstream.length})</h5>
      {trace.upstream.map(r => <Link key={r.uid + r.relationship} r={r} onOpen={open} />)}
      <h5>Downstream ({trace.downstream.length + trace.children.length})</h5>
      {trace.downstream.map(r => <Link key={r.uid + r.relationship} r={r} onOpen={open} />)}
      {trace.children.map(r => <Link key={r.uid} r={r} onOpen={open} />)}
      <Development uid={uid} refresh={`${tick}:${state._lastCommit || ''}`} />

      <h4>Progress and impact</h4>
      <div className="ins-row">
        <span style={{ width: 80 }}>Progress</span>
        <div className="grow"><Bar value={progress.progress_pct ?? progress.percent ?? progress.completion_pct ?? 0} label="Progress" /></div>
        <span>{pct(progress.progress_pct ?? progress.percent ?? progress.completion_pct ?? 0)}</span>
      </div>
      <details><summary className="ins-muted">Raw progress and impact data</summary>
        <pre style={{ fontSize: 12, overflow: 'auto', maxHeight: 320, whiteSpace: 'pre' }}>{JSON.stringify({ progress, impact }, null, 2)}</pre></details>
      <button className="nt-btn nt-btn-ghost" onClick={() => act(async () => { const c = await api.requirements.clone(uid); window.dispatchEvent(new Event('groma:tree-changed')); open(c.uid); }, 'Cloned')}>Clone this item</button>

      <h4>Writing quality (advisory)</h4>
      {findings.length === 0 ? <div className="ins-muted">No suggestions.</div>
        : findings.map(f => <div key={f.code} className="ins-row"><span className="ins-pill amber">{f.code}</span><span className="grow">{f.message}</span></div>)}
      {visibleSimilar.length > 0 && <>
        <h5>Similar items</h5>
        {visibleSimilar.map(s => (
          <div key={s.uid} className="ins-row">
            <span className="mono">{s.id}</span><span className="grow" title={s.title}>{s.title}</span>
            <span className="ins-pill">{Math.round(s.similarity_score * 100)}%</span>
            <button className="nt-btn nt-btn-ghost" onClick={() => open(s.uid)}>Open</button>
            <button className="nt-btn nt-btn-ghost" onClick={() => setIgnored(l => [...l, s.uid])}>Ignore</button>
          </div>))}
      </>}

      <h4>Reviews and approvals</h4>
      <div className="ins-muted">Request reviews and approve this version from the Approval section on the Content tab.</div>
    </div>
  );
}

/** Why the saved item cannot be approved now, in words, or '' when approving it will work (#423). */
export function approveBlocker({ draft, moves, status, wf }) {
  if (!moves || draft?.status === 'approved') return '';            // not known, or approving a changed text again
  const option = moves.find(m => m.to === 'approved');
  if (!option) {
    if (!wf?.states?.some(s => s.id === 'approved')) return `${labelOf.plain(draft?.status || status)} items of this type are not approved.`;
    const from = wf.states.filter(s => (wf.transitions[s.id] || []).includes('approved')).map(s => s.label || labelOf.plain(s.id));
    return `Move it to ${from.join(' or ')} first, then approve it.`;
  }
  return option.problem || (option.rules?.checks || []).find(c => c.mode === 'error')?.message || '';
}

/** Where a requirement is approved (#391); moving it to Approved records the same approval (#423): request reviews, approve exactly this version (a record bound
 * to the content hash), and see the status, which is read-only and follows the recorded approvals. */
export function ApprovalSection({ uid, draft, dirty, onChanged, readOnly = false }) {
  const { state, toast } = useApp();
  const user = state.enums?._current_user || localStorage.getItem('groma:username') || 'user';
  const [data, setData] = useState(null);
  const [reviewers, setReviewers] = useState('');
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(false);
  const [moves, setMoves] = useState(null);        // where the saved item can go next; null when that is not known
  useEffect(() => {
    let live = true;
    Promise.resolve(api.requirements.transitions?.(uid)).then(r => live && setMoves(r?.transitions || null)).catch(() => live && setMoves(null));
    return () => { live = false; };
  }, [uid, tick, draft?.version, draft?.content_hash, draft?.approval?.status, dirty]);
  useEffect(() => {
    let live = true;
    Promise.all([api.requirements.reviewRequests(uid), api.requirements.approvals(uid)])
      .then(([reviews, approvals]) => live && setData({ reviews, approvals }))
      .catch(() => live && setData({ reviews: [], approvals: { approvals: [], current_hash: null } }));
    return () => { live = false; };
  }, [uid, tick, state._lastCommit, draft?.content_hash]);
  const act = async (fn, ok) => {
    setBusy(true);
    try { await fn(); toast(ok, 'success'); setTick(n => n + 1); onChanged?.(); }
    catch (e) { toast(e.message, 'error'); }
    finally { setBusy(false); }
  };
  if (!data) return <div className="ins-muted">Loading approvals…</div>;
  const { reviews, approvals } = data;
  const status = draft?.approval?.status || 'draft';
  // Approved and still the same content that was approved: the record is bound to the content hash.
  const signed = approvals.current?.signed_hash;
  const stale = approvalStale(draft) || (status === 'approved' && Boolean(signed) && signed !== approvals.current_hash);
  const approvedNow = status === 'approved' && !stale;
  const blocker = approveBlocker({ draft, moves, status, wf: resolveWorkflow(draft?.req_type, state.hierarchy, state.workflow) });
  return (
    <div className="approval-section" aria-label="Approval">
      <div className="ins-row" style={{ gap: 10 }}>
        <span>Status: <b className={`ins-pill ${approvedNow ? 'green' : status === 'approved' ? 'amber' : ''}`}>{labelOf.plain(status)}</b></span>
        {draft?.approval?.approved_by && <span className="ins-muted">by {draft.approval.approved_by}
          {draft.approval.approved_date ? ` on ${String(draft.approval.approved_date).slice(0, 10)}` : ''}</span>}
        {status === 'approved' && !approvedNow && <span className="ins-pill amber">content changed since approval</span>}
      </div>
      {!readOnly && <div style={{ display: 'flex', gap: 6, marginTop: 6, flexWrap: 'wrap' }}>
        <input className="nt-input" aria-label="Reviewers" placeholder="Reviewers, comma separated" value={reviewers}
          onChange={e => setReviewers(e.target.value)} style={{ flex: 1, minWidth: 180 }} />
        <button type="button" className="nt-btn" disabled={busy || !reviewers.trim()}
          onClick={() => act(async () => { await api.requirements.requestReview(uid, reviewers.split(',').map(x => x.trim()).filter(Boolean)); setReviewers(''); }, 'Review requested')}>
          Request review</button>
        {!approvedNow && <button type="button" className="nt-btn nt-btn-primary" disabled={busy || dirty || Boolean(blocker)}
          title={dirty ? 'Save first: an approval is for the saved version' : blocker || `Approve v${draft?.version} exactly as it is now`}
          onClick={() => act(() => api.requirements.approve(uid, { approved_by: user, content_hash: approvals.current_hash }), 'Approved')}>
          Approve this version</button>}
      </div>}
      {!readOnly && !approvedNow && (dirty || blocker) && <div className="ins-muted" role="note">
        {dirty ? 'Save your changes first: an approval is for the saved version.' : blocker}</div>}
      {reviews.length > 0 && <h5 style={{ margin: '8px 0 2px' }}>Reviews</h5>}
      {reviews.map(r => (
        <div key={r.id} className="ins-row"><span className="grow">{r.reviewer} (v{r.version})</span>
          <span className={`ins-pill ${r.status === 'stale' ? 'amber' : r.status === 'approved' ? 'green' : ''}`}>{r.status === 'stale' ? 'content changed since requested' : r.status}</span></div>))}
      {(approvals.approvals || []).length > 0 && <h5 style={{ margin: '8px 0 2px' }}>Approval history</h5>}
      {(approvals.approvals || []).map((a, i) => (
        <div key={i} className="ins-row">
          <span className="grow">Approved by {a.approved_by} at v{a.version}{a.date ? ` on ${String(a.date).slice(0, 10)}` : ''}</span>
        </div>))}
    </div>
  );
}
