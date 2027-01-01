/**
 * unsaved.js -- The one guard in front of everything that would close an edited item (#422).
 *
 * An editor registers itself with useUnsaved() while it has changes. AppContext asks mayLeave() before any action
 * that would close it, and code that opens something after a request of its own asks first. With nothing unsaved
 * the answer comes at once and nothing is shown.
 */
import { useEffect, useRef } from 'react';
import { useApp } from './AppContext';

const open = new Map();          // uid -> { label, save, discard }
let ask = null;                  // set by UnsavedHost: (entry) => Promise<'save' | 'discard' | 'stay'>
let asking = null;

export const hasUnsaved = () => open.size > 0;

/** Stop guarding an item: it was saved, its edit was dropped, or it was deleted. */
export const forgetUnsaved = (uid) => { open.delete(uid); };

export function setAsker(fn) { ask = fn; }

/** True when the open item may be closed: nothing is unsaved, or the person saved or discarded it. */
export function mayLeave() {
  if (!open.size) return Promise.resolve(true);
  asking ??= (async () => {
    for (const [uid, entry] of [...open]) {
      const answer = ask ? await ask(entry) : 'discard';
      if (answer === 'stay') return false;
      if (answer === 'save' && !await entry.save()) return false;     // the save said why it failed
      if (answer === 'discard') entry.discard();
      forgetUnsaved(uid);
    }
    return true;
  })().finally(() => { asking = null; });
  return asking;
}

/** Registers the item being edited while ``dirty``, and clears its mark when it is saved or closed. */
export function useUnsaved(uid, dirty, { label, save, discard }) {
  const { dispatch } = useApp();
  const now = useRef({});
  now.current = { label, save, discard };
  useEffect(() => {
    if (!dirty) return undefined;
    open.set(uid, { get label() { return now.current.label; }, save: () => now.current.save(), discard: () => now.current.discard() });
    dispatch({ type: 'MARK_DIRTY', uid });
    return () => { forgetUnsaved(uid); dispatch({ type: 'MARK_CLEAN', uid }); };
  }, [dirty, uid]);
}
