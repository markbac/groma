/**
 * IterationsPanel.jsx -- Iterations: sprints, phases and gates. Scrum, Waterfall, Kanban or a mix of the first two.
 */

import { Panel } from './Advanced/Panel';
import { useState, useEffect } from 'react';
import { useApp, useCan } from '../AppContext';
import { api } from '../api';
import { confirmAction } from '../kit';
import './IterationsPanel.css';

// ``gate``: the method reviews a phase at a gate, so the iteration has a gate date.
const METHODS = {
  scrum: { label: 'Scrum: sprints' },
  kanban: { label: 'Kanban: continuous flow' },
  waterfall: { label: 'Waterfall: phases and gates', gate: true },
  wagile: { label: 'Mixed: sprints with gates', gate: true },
};
const STATUSES = { planned: 'Planned', active: 'Active', completed: 'Completed', closed: 'Closed' };

const formOf = (it) => ({
  id: it?.id || '', title: it?.title || '', methodology: it?.methodology || 'scrum', start: it?.start_date || '', end: it?.end_date || '',
  gate: it?.milestone_date || '', capacity: String(it?.capacity_story_points ?? 40), status: it?.status || 'planned', notes: it?.notes || '',
});

export function IterationsPanel({ onClose }) {
  const { toast } = useApp();
  const can = useCan();
  const [iterations, setIterations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);     // id of the saved iteration shown, or null
  const [form, setForm] = useState(null);             // null: nothing chosen and nothing being added
  const [metrics, setMetrics] = useState(null);
  const [error, setError] = useState(null);

  /** Show ``id``, or the first iteration when it is not given. */
  const load = async (id) => {
    try {
      const data = await api.iterations.list();
      setIterations(data);
      const it = data.find(i => i.id === id) || data[0];
      if (it) await show(it); else { setSelected(null); setForm(null); setMetrics(null); }
    } catch (err) { toast.error('Could not load iterations: ' + err.message); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const show = async (it) => {
    setSelected(it.id); setForm(formOf(it)); setError(null);
    setMetrics(await api.iterations.metrics(it.id).catch(() => null));
  };

  const startNew = () => {
    setSelected(null); setMetrics(null); setError(null);
    let n = iterations.length + 1;
    while (iterations.some(i => i.id === `sprint-${n}`)) n += 1;
    setForm({ ...formOf(null), id: `sprint-${n}`, title: `Sprint ${n}` });
  };

  const reversed = Boolean(form?.start && form?.end && form.end < form.start);
  const set = (key) => (e) => setForm(f => ({ ...f, [key]: e.target.value }));

  const save = async (e) => {
    e.preventDefault();
    const id = form.id.trim();
    if (!id || !form.title.trim() || reversed) return;
    setError(null);
    try {
      await api.iterations.create({
        id, title: form.title.trim(), methodology: form.methodology, start_date: form.start || null, end_date: form.end || null,
        milestone_date: METHODS[form.methodology]?.gate ? form.gate || null : null,
        capacity_story_points: parseFloat(form.capacity) || 0, status: form.status, notes: form.notes,
      });
      toast.success(`Saved iteration '${id}'`);
      await load(id);
    } catch (err) { setError(err.message); }
  };

  const remove = async () => {
    if (!await confirmAction({ title: `Delete iteration '${selected}'?`, confirm: 'Delete', danger: true })) return;
    try {
      await api.iterations.delete(selected);
      toast.success(`Deleted iteration '${selected}'`);
      await load();
    } catch (err) { toast.error('Could not delete the iteration: ' + err.message); }
  };

  const input = (key, label, props = {}) => (
    <div className="it-field">
      <label htmlFor={`it-${key}`}>{label}</label>
      <input className="nt-input" id={`it-${key}`} type="text" value={form[key]} onChange={set(key)} disabled={!can('write')} {...props} />
    </div>
  );
  const choice = (key, label, options) => (
    <div className="it-field">
      <label htmlFor={`it-${key}`}>{label}</label>
      <select className="nt-select" id={`it-${key}`} value={form[key]} onChange={set(key)} disabled={!can('write')}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </div>
  );

  return (
    <Panel title="Iterations" onClose={onClose} wide raw>
      <div className="panel-body it-page">
        <div className="it-list">
          <div className="it-list-head">
            <span>All iterations</span>
            {can('write') && <button className="nt-btn nt-btn-primary" onClick={startNew}>+ New</button>}
          </div>
          {loading && <div className="panel-loading"><div className="nt-spinner" /></div>}
          {iterations.map(it => (
            <button key={it.id} type="button" className="it-row" aria-current={selected === it.id ? 'true' : undefined} onClick={() => show(it)}>
              <b>{it.title || it.id}</b>
              <span>{(METHODS[it.methodology] || METHODS.scrum).label.split(':')[0]} · {STATUSES[it.status] || it.status}</span>
            </button>
          ))}
        </div>

        {!loading && !form && (
          <div className="it-empty" role="note">
            <p>No iterations yet. An iteration is a sprint or a phase: give it dates, then set it on work items to plan them.</p>
            {can('write') && <p>Choose <b>+ New</b> to add the first one.</p>}
          </div>
        )}

        {form && (
          <form onSubmit={save} className="it-form" aria-label={selected ? `Iteration ${selected}` : 'New iteration'}>
            <div className="it-columns">
              {input('id', 'ID', { required: true, disabled: Boolean(selected) || !can('write') })}
              {choice('methodology', 'How you work', Object.entries(METHODS).map(([v, m]) => [v, m.label]))}
            </div>
            {input('title', 'Title', { required: true })}
            <div className="it-columns">
              {input('start', 'Start date', { type: 'date' })}
              {input('end', 'End date', { type: 'date', min: form.start || undefined, 'aria-invalid': reversed || undefined })}
              {METHODS[form.methodology]?.gate && input('gate', 'Gate date', { type: 'date' })}
            </div>
            {reversed && <div className="ins-error" role="alert">The end date is before the start date.</div>}
            <div className="it-columns">
              {input('capacity', 'Capacity (points)', { type: 'number', min: 0 })}
              {choice('status', 'Status', Object.entries(STATUSES))}
            </div>
            {selected && metrics && <Progress m={metrics} capacity={parseFloat(form.capacity) || 0} />}
            {error && <div className="ins-error" role="alert">{error}</div>}
            <div className="it-actions">
              {selected && can('delete') && <button type="button" className="nt-btn nt-btn-danger" onClick={remove}>Delete</button>}
              {can('write') && <button type="submit" className="nt-btn nt-btn-primary" disabled={reversed}>Save iteration</button>}
            </div>
          </form>
        )}
      </div>
    </Panel>
  );
}

/** Done, in progress and not started, in items and in points against the capacity (#431). */
function Progress({ m, capacity }) {
  if (!m.total_requirements) return <div className="it-progress" role="note">No work items are planned in this iteration yet.</div>;
  return (
    <section className="it-progress" aria-label="Progress">
      <b>{m.completion_percentage}% of items done</b>
      <div className="it-columns">
        <span>Done: <b>{m.done}</b></span>
        <span>In progress: <b>{m.in_progress}</b></span>
        <span>Not started: <b>{m.not_started}</b></span>
        {m.cancelled > 0 && <span>Cancelled: <b>{m.cancelled}</b> (left out)</span>}
      </div>
      <div>
        {m.total_points > 0 ? <>Points: <b>{m.done_points}</b> of <b>{m.total_points}</b> done</> : 'Points: nothing is estimated'}
        {capacity > 0 && m.total_points > 0 && <>, against a capacity of <b>{capacity}</b>
          {m.total_points > capacity && <span className="ins-pill amber"> {m.total_points - capacity} over capacity</span>}</>}
      </div>
    </section>
  );
}
