/** ProductScope.jsx -- Lists start on the product chosen in the top bar; "All products" widens one of them (#427). */
import { useState } from 'react';
import { useApp } from '../AppContext';

/** ``product`` is the id to ask the server for (undefined: everything); ``control`` is the choice, for the toolbar. */
export function useProductScope() {
  const { state } = useApp();
  const [all, setAll] = useState(false);
  const active = state.activeProduct;
  const control = active ? (
    <select className="nt-select product-scope" aria-label="Show items of" value={all ? 'all' : 'one'} onChange={e => setAll(e.target.value === 'all')}>
      <option value="one">{active.title || active.id}</option>
      <option value="all">All products</option>
    </select>
  ) : null;
  return { product: all ? undefined : active?.id, all: all || !active, control };
}
