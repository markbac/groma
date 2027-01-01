/** ItemPicker.jsx -- Pick an item by id or title. ``family`` limits the choice to requirements or to work items;
 * ``accept`` is a further test on each search hit. */
import { useEffect, useState } from 'react';
import { useApp } from '../AppContext';
import { api } from '../api';
import { labelOf } from '../labels';

export function ItemPicker({ value, onChange, family, accept, id }) {
  const { state } = useApp();
  const [q, setQ] = useState('');
  const [hits, setHits] = useState([]);
  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => api.search(q.trim(), accept ? 50 : 12).then(r => setHits((r || []).filter(h => h.type === 'requirement'))).catch(() => {}), 200);
    return () => clearTimeout(t);
  }, [q, !accept]);
  const wanted = hits.filter(h => (!family || !h.req_type || labelOf.family(h.req_type, state.hierarchy) === family) && (!accept || accept(h))).slice(0, 12);
  return (
    <span className="item-picker">
      {value ? <span className="item-picker-value">{value.id} {value.title}
        <button type="button" className="nt-btn nt-btn-ghost" aria-label="Clear" onClick={() => onChange(null)}>✕</button></span>
        : <input id={id} className="nt-input" value={q} onChange={e => setQ(e.target.value)} placeholder="Search by id or title" />}
      {!value && wanted.length > 0 && (
        <span className="item-picker-list" role="listbox">
          {wanted.map(h => <button type="button" role="option" key={h.uid} onClick={() => { onChange({ uid: h.uid, id: h.id, title: h.title, req_type: h.req_type }); setQ(''); }}>
            <span className="mono">{h.id}</span> {h.title}</button>)}
        </span>
      )}
    </span>
  );
}
