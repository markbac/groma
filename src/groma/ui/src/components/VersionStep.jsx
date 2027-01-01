/**
 * VersionStep.jsx -- The version step of a commit, with the same words in both commit dialogs (#426). The step that
 * fits the change is chosen for you, with the reason; picking another one keeps your choice.
 */
import { useEffect, useState } from 'react';
import { api } from '../api';
import './CommitModal.css';

const STEPS = [
  ['patch', 'Wording and details: title, owner, status, links'],
  ['minor', 'Acceptance criteria, rationale or other content changed'],
  ['major', 'The statement itself changed'],
];

/** ``uids`` are the items to commit; ``draft`` holds the unsaved content of the one being edited. */
export function useVersionStep(uids, draft) {
  const [step, setStep] = useState('patch');
  const [touched, setTouched] = useState(false);
  const [why, setWhy] = useState(null);
  const key = uids.join(' ');
  useEffect(() => {
    if (!key) { setWhy(null); return undefined; }
    let live = true;
    api.git.versionStep({ uids: key.split(' '), ...(draft ? { draft } : {}) }).then(s => {
      if (!live || !s?.step) return;
      setWhy(s);
      if (!touched) setStep(s.step);
    }).catch(() => {});
    return () => { live = false; };
  }, [key]);
  return { step, why, several: uids.length > 1, choose: (v) => { setTouched(true); setStep(v); } };
}

export function VersionStep({ step, why, several, choose }) {
  return (
    <div className="field-group">
      <span className="field-label" id="version-step">Version step</span>
      <div className="increment-group" role="radiogroup" aria-labelledby="version-step">
        {STEPS.map(([v, desc]) => (
          <label key={v} className={`increment-option ${step === v ? 'active' : ''}`}>
            <input type="radio" name="increment" value={v} checked={step === v} onChange={() => choose(v)} />
            <span className="increment-label">{v.toUpperCase()}</span>
            <span className="increment-desc">{desc}</span>
          </label>
        ))}
      </div>
      {why?.reason && <div className="text-muted" role="status" style={{ fontSize: 12 }}>
        Suggested: {why.step}. {several && why.id ? `${why.id}: ` : ''}{why.reason}.</div>}
      {several && <div className="text-muted" style={{ fontSize: 12 }}>
        New items keep their first version; each changed item moves one step from its last committed version.</div>}
    </div>
  );
}
