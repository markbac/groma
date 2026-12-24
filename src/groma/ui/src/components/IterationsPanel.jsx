/**
 * IterationsPanel.jsx -- Iteration, Sprint, Phase & Milestone Manager.
 * Flexible methodology support: Scrum, Waterfall, Wagile (hybrid), and Kanban.
 */

import { Panel } from './Advanced/Panel';
import { useState, useEffect } from 'react';
import { useApp, useCan } from '../AppContext';
import { api } from '../api';
import { confirmAction } from '../kit';

export function IterationsPanel({ onClose }) {
  const { toast } = useApp();
  const can = useCan();
  const [iterations, setIterations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedIt, setSelectedIt] = useState(null);
  const [metrics, setMetrics] = useState(null);

  const [id, setId] = useState('');
  const [title, setTitle] = useState('');
  const [methodology, setMethodology] = useState('scrum');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [milestoneDate, setMilestoneDate] = useState('');
  const [capacity, setCapacity] = useState('40');
  const [status, setStatus] = useState('planned');
  const [notes, setNotes] = useState('');

  const loadAll = async () => {
    setLoading(true);
    try {
      const data = await api.iterations.list();
      setIterations(data);
      if (data.length > 0 && !selectedIt) {
        handleSelect(data[0]);
      }
    } catch (err) {
      toast.error('Failed to load iterations: ' + err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSelect = async (it) => {
    setSelectedIt(it);
    setId(it.id);
    setTitle(it.title || '');
    setMethodology(it.methodology || 'scrum');
    setStartDate(it.start_date || '');
    setEndDate(it.end_date || '');
    setMilestoneDate(it.milestone_date || '');
    setCapacity(String(it.capacity_story_points || 40));
    setStatus(it.status || 'planned');
    setNotes(it.notes || '');

    try {
      const m = await api.iterations.metrics(it.id);
      setMetrics(m);
    } catch {
      setMetrics(null);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!id.trim() || !title.trim()) return;
    try {
      await api.iterations.create({
        id: id.trim(),
        title: title.trim(),
        methodology,
        start_date: startDate || null,
        end_date: endDate || null,
        milestone_date: milestoneDate || null,
        capacity_story_points: parseFloat(capacity) || 0,
        status,
        notes,
      });
      toast.success(`Saved iteration '${id.trim()}'`);
      await loadAll();
    } catch (err) {
      toast.error('Failed to save iteration: ' + err.message);
    }
  };

  const handleDelete = async (itId) => {
    if (!await confirmAction({ title: `Delete iteration '${itId}'?`, confirm: 'Delete', danger: true })) return;
    try {
      await api.iterations.delete(itId);
      toast.success(`Deleted iteration '${itId}'`);
      setSelectedIt(null);
      await loadAll();
    } catch (err) {
      toast.error('Failed to delete iteration: ' + err.message);
    }
  };

  return (
    <Panel title="Iterations and gates" onClose={onClose} wide raw>

        <div className="panel-body" style={{ padding: 16, display: 'grid', gridTemplateColumns: '260px 1fr', gap: 16 }}>
          {/* Left list */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8, borderRight: '1px solid var(--nt-border)', paddingRight: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: 12, fontWeight: 600 }}>Iterations & Gates</span>
              <button className="nt-btn nt-btn-primary" onClick={() => {
                setSelectedIt(null);
                setId(`sprint-${Date.now().toString().slice(-4)}`);
                setTitle('New Sprint');
                setMethodology('scrum');
                setStatus('planned');
              }}>+ New</button>
            </div>

            {loading ? (
              <div className="panel-loading"><div className="nt-spinner" /></div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, overflowY: 'auto' }}>
                {iterations.map(it => (
                  <div
                    key={it.id}
                    onClick={() => handleSelect(it)}
                    style={{
                      padding: 8,
                      borderRadius: 6,
                      background: selectedIt?.id === it.id ? 'var(--nt-subtle)' : 'var(--nt-surface)',
                      border: '1px solid var(--nt-border)',
                      cursor: 'pointer',
                    }}
                  >
                    <div style={{ fontWeight: 600, fontSize: 12, color: 'var(--nt-text)' }}>{it.title || it.id}</div>
                    <div style={{ fontSize: 12, color: 'var(--nt-subtle-text)', marginTop: 2 }}>
                      <span className="mono" style={{ color: 'var(--nt-accent)' }}>{(it.methodology || 'scrum').toUpperCase()}</span> | {it.status}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Right form & metrics */}
          <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Iteration ID</label>
                <input className="nt-input" type="text" value={id} onChange={e => setId(e.target.value)} required style={{ width: '100%', fontSize: 12, padding: 6 }} />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Methodology Mode</label>
                <select className="nt-select" value={methodology} onChange={e => setMethodology(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }}>
                  <option value="scrum">Scrum (Sprint Backlog & Velocity)</option>
                  <option value="waterfall">Waterfall (Phase & Gate Review)</option>
                  <option value="wagile">Wagile (Hybrid Sprint + Gate)</option>
                  <option value="kanban">Kanban (Continuous Flow)</option>
                </select>
              </div>
            </div>

            <div>
              <label style={{ fontSize: 12, fontWeight: 600 }}>Title / Milestone Name</label>
              <input className="nt-input" type="text" value={title} onChange={e => setTitle(e.target.value)} required style={{ width: '100%', fontSize: 12, padding: 6 }} />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Start Date</label>
                <input className="nt-input" type="date" value={startDate} onChange={e => setStartDate(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }} />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>End Date</label>
                <input className="nt-input" type="date" value={endDate} onChange={e => setEndDate(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }} />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Gate / Milestone Date</label>
                <input className="nt-input" type="date" value={milestoneDate} onChange={e => setMilestoneDate(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }} />
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Story Point Capacity</label>
                <input className="nt-input" type="number" value={capacity} onChange={e => setCapacity(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }} />
              </div>
              <div>
                <label style={{ fontSize: 12, fontWeight: 600 }}>Status</label>
                <select className="nt-select" value={status} onChange={e => setStatus(e.target.value)} style={{ width: '100%', fontSize: 12, padding: 6 }}>
                  <option value="planned">Planned</option>
                  <option value="active">Active</option>
                  <option value="completed">Completed</option>
                  <option value="closed">Closed</option>
                </select>
              </div>
            </div>

            {/* Metrics summary card */}
            {metrics && (
              <div style={{
                background: 'var(--nt-surface)',
                border: '1px solid var(--nt-border)',
                borderRadius: 6,
                padding: 12,
                fontSize: 12,
              }}>
                <div style={{ fontWeight: 600, color: 'var(--nt-text)', marginBottom: 6 }}>
                  Progress & Burndown Metrics ({metrics.completion_percentage}% Approved)
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: 8 }}>
                  <div>Total Items: <b>{metrics.total_requirements}</b></div>
                  <div>Approved: <b style={{ color: 'var(--nt-ok)' }}>{metrics.approved}</b></div>
                  <div>In Review: <b>{metrics.in_review}</b></div>
                  <div>Draft: <b>{metrics.draft}</b></div>
                </div>
              </div>
            )}

            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: 8 }}>
              {selectedIt && can('delete') && (
                <button type="button" className="nt-btn nt-btn-danger" onClick={() => handleDelete(selectedIt.id)}>
                  Delete
                </button>
              )}
              <button type="submit" className="nt-btn nt-btn-primary">
                Save Iteration
              </button>
            </div>
          </form>
        </div>
    </Panel>
  );
}
