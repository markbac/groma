/**
 * NewItem.jsx -- The one form behind every create button (#433): type, title and parent. Nothing is saved until
 * Create, so Cancel leaves nothing behind.
 *
 *   const body = await askNewItem({ types: ['epic', 'story'], type: 'story', parent });
 *   if (!body) return;          // cancelled
 *
 * ``parent`` is ``{uid, id, title, req_type}``; the types offered are those the hierarchy allows under it.
 * <NewItemHost /> is mounted once in App. Without it (a unit test) the first choice is taken with a "New ..." title.
 */

import { useEffect, useId, useState } from 'react';
import { useApp } from '../AppContext';
import { labelOf } from '../labels';
import { Dialog } from './Dialog';
import { ItemPicker } from './ItemPicker';

let show = null;

export function askNewItem({ heading, types = [], type, typeLabel, parent = null, note } = {}) {
  const first = type || types[0] || 'functional';
  if (!show) return Promise.resolve({ title: `New ${typeLabel || first}`, req_type: first, parentId: parent?.uid || null });
  return new Promise(resolve => show({ heading, types: types.length ? types : [first], type: first, parent, note, resolve }));
}

export function NewItemHost() {
  const [req, setReq] = useState(null);
  useEffect(() => {
    show = setReq;
    return () => { show = null; };
  }, []);
  if (!req) return null;
  return <NewItemForm {...req} onDone={(body) => { setReq(null); req.resolve(body); }} />;
}

function NewItemForm({ heading, types, type: first, parent: under, note, onDone }) {
  const { state } = useApp();
  const id = useId();
  const [parent, setParent] = useState(under);
  const [chosen, setChosen] = useState(first);
  const [title, setTitle] = useState('');
  const rules = state.hierarchy?.hierarchy;
  const allowedUnder = (p) => rules?.[p?.req_type]?.allowed_children;
  const fits = parent && allowedUnder(parent) ? types.filter(t => allowedUnder(parent).includes(t)) : types;
  const choices = fits.length ? fits : types;
  const type = choices.includes(chosen) ? chosen : choices[0];
  const label = labelOf.type(type, state.hierarchy).toLowerCase();
  const create = (e) => {
    e.preventDefault();
    if (title.trim()) onDone({ title: title.trim(), req_type: type, parentId: parent?.uid || null });
  };
  return (
    <Dialog title={heading || (choices.length > 1 ? 'New item' : `New ${label}`)} label="New item" width={480} onClose={() => onDone(null)} footer={<>
      <button type="button" className="nt-btn" onClick={() => onDone(null)}>Cancel</button>
      <button type="submit" form={`${id}-form`} className="nt-btn nt-btn-primary" disabled={!title.trim()}>Create</button>
    </>}>
      <form id={`${id}-form`} className="new-item-form" onSubmit={create}>
        {note && <p className="text-muted">{note}</p>}
        <div className="field-group">
          <label className="field-label" htmlFor={`${id}-type`}>Type</label>
          {choices.length > 1
            ? <select id={`${id}-type`} className="nt-select" value={type} onChange={e => setChosen(e.target.value)}>
                {choices.map(t => <option key={t} value={t}>{labelOf.type(t, state.hierarchy)}</option>)}</select>
            : <span id={`${id}-type`}>{labelOf.type(type, state.hierarchy)}</span>}
        </div>
        <div className="field-group">
          <label className="field-label" htmlFor={`${id}-title`}>Title</label>
          <input id={`${id}-title`} data-autofocus className="nt-input" value={title} onChange={e => setTitle(e.target.value)} />
        </div>
        <div className="field-group">
          <label className="field-label" htmlFor={`${id}-parent`}>Parent <span className="text-muted">(optional)</span></label>
          <ItemPicker id={`${id}-parent`} value={parent} onChange={setParent} accept={h => (allowedUnder(h) || []).includes(type)} />
        </div>
      </form>
    </Dialog>
  );
}
