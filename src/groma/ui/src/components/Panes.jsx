/**
 * Panes.jsx -- A list beside its detail. In a narrow window one shows at a time, with the kit's switcher along the
 * bottom; choosing an item brings the detail forward. Both stay mounted, so unsaved edits survive switching.
 */
import { useEffect, useRef, useState } from 'react';
import { useApp } from '../AppContext';
import { useNarrow } from '../kit';

/** Returns ``hidden(i)`` for pane 0 (list) and 1 (detail), and the switcher to put after them. */
export function usePanes(...labels) {
  const { state } = useApp();
  const narrow = useNarrow();
  const [pane, setPane] = useState(state.selectedUid ? 1 : 0);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    setPane(state.selectedUid ? 1 : 0);
  }, [state.selectedUid, state.selections]);
  const switcher = narrow && (
    <nav className="nt-pane-tabs" aria-label="Panes">
      {labels.map((label, i) => (
        <button key={label} type="button" aria-current={pane === i} onClick={() => setPane(i)}>{label}</button>
      ))}
    </nav>
  );
  return { hidden: (i) => narrow && pane !== i, switcher };
}
