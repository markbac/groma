/**
 * ResolveDialog.jsx -- Accept a decision: the decision text (required), rationale, the chosen option and an
 * optional linked decision or ADR. Requirements that refer to it are asked to check their wording (#371).
 */

import { useState, useEffect } from 'react';
import { api } from '../api';
import './CommitModal.css';
import { Dialog } from './Dialog';

export default function ResolveDialog({ tbd, onResolved, onClose }) {
  const [decision, setDecision] = useState('');
  const [rationale, setRationale] = useState('');
  const [chosen, setChosen] = useState('');
  const [linked, setLinked] = useState('');
  const [decisions, setDecisions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [full, setFull] = useState(tbd);      // the decision itself: a list entry does not say what waits on it (#441)

  useEffect(() => {
    api.decisions.list().then(list => setDecisions(list.filter(d => d.uid !== tbd.uid))).catch(() => {});
    api.decisions.get(tbd.uid).then(d => d && setFull(d)).catch(() => {});
  }, [tbd.uid]);

  const submit = async () => {
    if (!decision.trim()) return;
    setBusy(true); setError(null);
    try {
      const body = { decision: decision.trim() };
      if (rationale.trim()) body.rationale = rationale.trim();
      if (chosen) body.chosen_option = chosen;
      if (linked) body.linked_decision = linked;
      await onResolved(body);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const affected = full.waiting ?? (full.referenced_by ?? full.affected_requirements ?? []).map(uid => ({ uid }));
  const options = full.content?.options ?? [];

  return (
    <Dialog title={`Accept ${tbd.id}`} onClose={() => !busy && onClose()} footer={<>
          <button className="nt-btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button className="nt-btn nt-btn-primary" onClick={submit} disabled={!decision.trim() || busy}>
            {busy ? <span className="nt-spinner" /> : 'Accept decision'}
          </button>
    </>}>
          {options.length > 0 && (
            <div className="field-group">
              <label className="field-label" htmlFor="resolve-option">Chosen option <span className="field-label-optional">(optional)</span></label>
              <select className="nt-select" id="resolve-option" value={chosen} onChange={e => setChosen(e.target.value)}>
                <option value="">None</option>
                {options.map((o, i) => <option key={o.id || i} value={o.id || o.title}>{o.title || o.id}</option>)}
              </select>
            </div>
          )}
          <div className="field-group">
            <label className="field-label" htmlFor="resolve-decision">Decision</label>
            <textarea className="nt-textarea" id="resolve-decision" rows={3} data-autofocus value={decision}
              onChange={e => setDecision(e.target.value)} placeholder="What was decided?" />
          </div>
          <div className="field-group">
            <label className="field-label" htmlFor="resolve-rationale">Rationale <span className="field-label-optional">(optional)</span></label>
            <textarea className="nt-textarea" id="resolve-rationale" rows={2} value={rationale} onChange={e => setRationale(e.target.value)} />
          </div>
          <div className="field-group">
            <label className="field-label" htmlFor="resolve-link">Linked decision or ADR <span className="field-label-optional">(optional)</span></label>
            <select className="nt-select" id="resolve-link" value={linked} onChange={e => setLinked(e.target.value)}>
              <option value="">None</option>
              {decisions.map(d => <option key={d.uid} value={d.uid}>{d.id} -- {d.title}</option>)}
            </select>
          </div>
          <div className="field-group">
            <div className="field-label">Waiting on this ({affected.length})</div>
            <div className="text-muted" style={{ fontSize: 12 }}>
              {affected.length
                ? 'Each of them will be asked to check that its wording still fits. Their text is not changed.'
                : 'Nothing refers to this decision.'}
            </div>
            {affected.some(r => r.id) && <ul className="resolve-waiting">{affected.map(r => <li key={r.uid}><span className="mono">{r.id}</span> {r.title}</li>)}</ul>}
          </div>
          {error && <div className="form-error" role="alert" style={{ color: 'var(--nt-bad)' }}>{error}</div>}
    </Dialog>
  );
}
