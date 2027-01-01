import { Panel } from './Panel';
import { useState, useEffect } from 'react';
import { useApp } from '../../AppContext';
import { api } from '../../api';
import { OverviewPanel } from '../Insight';
import { TraceGrid } from '../Views';
import { labelOf } from '../../labels';
import { useProductScope } from '../ProductScope';

const GAP_GROUPS = [
  ['missing_acceptance_criteria', 'No acceptance criteria'],
  ['missing_verification', 'Not verified yet'],
  ['missing_upstream_derivation', 'Not traced to a need or parent'],
];

/** Requirements with a traceability gap (#392), grouped by kind; each opens the item. */
function GapList({ onClose }) {
  const { state, dispatch } = useApp();
  const { product, control } = useProductScope();
  const [gaps, setGaps] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => { api.traceability.gaps(product).then(setGaps).catch(e => setError(e.message)); }, [product]);
  const open = (uid) => { dispatch({ type: 'SELECT', uid, artefactType: 'requirement' }); onClose?.(); };
  if (error) return <div className="ins-error" role="alert">{error}</div>;
  if (!gaps) return <div className="panel-loading"><div className="nt-spinner" /></div>;
  return (
    <div data-testid="trace-gaps">
      {control}
      {GAP_GROUPS.map(([key, label]) => (
        <section key={key} aria-label={label}>
          <h4>{label} <span className="ins-muted">({(gaps[key] || []).length})</span></h4>
          {(gaps[key] || []).length === 0 && <div className="ins-muted">None.</div>}
          {(gaps[key] || []).map(g => (
            <div key={g.uid} className="ins-row ins-clickable" role="button" tabIndex={0}
              onClick={() => open(g.uid)} onKeyDown={e => { if (e.key === 'Enter') open(g.uid); }}>
              <span className="mono">{g.id}</span><span className="grow" title={g.title}>{g.title}</span>
              <span className="ins-pill">{labelOf.type(g.type, state.hierarchy)}</span>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

export function TraceabilityPanel({ onClose }) {
  const { state } = useApp();
  const { activeProduct } = state;
  const [matrix, setMatrix] = useState(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState('grid');

  useEffect(() => {
    if (!activeProduct) { setLoading(false); return; }
    api.products.matrix(activeProduct.id)
      .then(setMatrix)
      .catch(() => setMatrix(null))
      .finally(() => setLoading(false));
  }, [activeProduct]);

  return (
    <Panel title="Traceability" onClose={onClose} wide raw>
        <div className="panel-body">
          <div className="ins-tabs" role="tablist">
            <button role="tab" aria-selected={mode === 'grid'} className="ins-tab" onClick={() => setMode('grid')}>Requirements × links</button>
            <button role="tab" aria-selected={mode === 'teams'} className="ins-tab" onClick={() => setMode('teams')}>Requirements × teams</button>
            <button role="tab" aria-selected={mode === 'types'} className="ins-tab" onClick={() => setMode('types')}>Coverage by type</button>
            <button role="tab" aria-selected={mode === 'gaps'} className="ins-tab" onClick={() => setMode('gaps')}>Gaps</button>
          </div>
          {mode === 'grid' && <TraceGrid product={activeProduct?.id} />}
          {mode === 'types' && <OverviewPanel onClose={onClose} view="coverage" />}
          {mode === 'gaps' && <GapList onClose={onClose} />}
          {mode === 'teams' && <>
          {!activeProduct && <div className="text-muted">Select a product first.</div>}
          {loading && <div className="panel-loading"><div className="nt-spinner" /></div>}
          {!loading && matrix && (
            <div className="trace-wrap">
              <table className="trace-table">
                <thead>
                  <tr>
                    <th className="trace-th trace-th--id">ID</th>
                    <th className="trace-th trace-th--title">Title</th>
                    {matrix.teams.map(t => (
                      <th key={t} className="trace-th trace-th--team">{t}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {matrix.requirements.map(r => (
                    <tr key={r.uid} className="trace-row">
                      <td className="trace-td trace-td--id mono">{r.id}</td>
                      <td className="trace-td trace-td--title">{r.title}</td>
                      {matrix.teams.map(t => (
                        <td key={t} className="trace-td trace-td--cell">
                          {r.teams[t] ? <span className="trace-check">✓</span> : ''}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!loading && matrix && matrix.teams.length === 0 && (
            <div className="text-muted">
              No teams allocated. Use Allocated To on requirements to populate this matrix.
            </div>
          )}
          </>}
        </div>
    </Panel>
  );
}
