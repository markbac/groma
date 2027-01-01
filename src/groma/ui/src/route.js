/**
 * route.js -- Page addresses (#372). Every area, tab and selected item is in the address, so Back, bookmarks
 * and reload work:
 *
 *   #/requirements/tree?item=<uid>&type=requirement&tab=links&product=sensor_pro
 *   #/work/board?product=sensor_pro
 *   #/decisions?item=<uid>
 *   #/settings/workflows
 *
 * The hash form needs nothing from the server, so it works from any path and in the desktop build.
 * Old links (`/?uid=...&type=...`) are read once and turned into the new form. Short links (`#/go/CL-FR-1`)
 * are looked up by App.jsx and then opened.
 */

export const AREAS = {
  requirements: { label: 'Requirements', tabs: ['tree', 'query', 'modules', 'baselines', 'changesets', 'writing', 'duplicates'] },
  work:         { label: 'Work',         tabs: ['issues', 'backlog', 'tree', 'board', 'roadmap', 'iterations'] },
  decisions:    { label: 'Decisions',    tabs: [] },
  principles:   { label: 'Principles',   tabs: ['library', 'cited'] },
  insights:     { label: 'Insights',     tabs: ['overview', 'gate', 'traceability', 'tests', 'health', 'views', 'diagrams'] },
  settings:     { label: 'Settings',     tabs: ['workflows', 'fields', 'vocabularies', 'templates', 'automation', 'webhooks', 'writing', 'users', 'repository'] },
};

export const DEFAULT_TAB = {
  requirements: 'tree', work: 'board', decisions: '', principles: 'library', insights: 'overview', settings: 'workflows',
};

// Tabs that were renamed or joined with another: their old addresses still open the right page (#442, #445, #450).
const MOVED = { 'requirements/table': 'query', 'insights/coverage': 'traceability', 'insights/trend': 'overview' };

/** Parse a location hash (and, for old links, the query string) into a route. */
export function parseRoute(hash = '', search = '') {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?');
  const parts = path.split('/').filter(Boolean);
  const params = new URLSearchParams(query);
  let area = AREAS[parts[0]] ? parts[0] : 'requirements';
  const asked = MOVED[`${area}/${parts[1]}`] || parts[1];
  let tab = asked && AREAS[area].tabs.includes(asked) ? asked : DEFAULT_TAB[area];
  let item = params.get('item') || null;
  let type = params.get('type') || null;
  if (!parts.length && search) {            // an old link: /?uid=...&type=...
    const old = new URLSearchParams(search);
    item = old.get('uid') || item;
    type = old.get('type') || type;
    if (type === 'tbd' || type === 'decision') { area = 'decisions'; tab = ''; }
    if (type === 'principle') { area = 'principles'; tab = 'library'; }
  }
  if (type === 'tbd') type = 'decision';
  return {
    area, tab, item, type: item ? (type || defaultType(area)) : null,
    editorTab: params.get('tab') || null, product: params.get('product') || null,
  };
}

/** The ID in a short link (`#/go/CL-FR-1`, where `/go/CL-FR-1` on the server sends the browser), or null. */
export function goRef(hash = '') {
  const m = /^#\/?go\/([^?#]+)/.exec(hash);
  if (!m) return null;
  try { return decodeURIComponent(m[1]); } catch { return m[1]; }
}

/** The short link to an item by its human ID, next to where the app is served (works under a sub-path). */
export function goLink(id, href = typeof window !== 'undefined' ? window.location.href : '') {
  const base = href.split('#')[0].split('?')[0].replace(/[^/]*$/, '');
  return `${base}go/${encodeURIComponent(id)}`;
}

/** The hash for a route. Empty parts are left out. */
export function buildRoute({ area = 'requirements', tab, item, type, editorTab, product }) {
  const path = [area, tab && tab !== DEFAULT_TAB[area] ? tab : null].filter(Boolean).join('/');
  const params = new URLSearchParams();
  if (item) params.set('item', item);
  if (item && type && type !== defaultType(area)) params.set('type', type);
  if (item && editorTab) params.set('tab', editorTab);
  if (product) params.set('product', product);
  const q = params.toString();
  return `#/${path}${q ? `?${q}` : ''}`;
}

function defaultType(area) {
  return area === 'decisions' ? 'decision' : area === 'principles' ? 'principle' : 'requirement';
}

const PRODUCT_KEY = 'groma:product';

/** The product last used in this browser for this repository (wrapped: storage can be unavailable). */
export function rememberedProduct(repoId) {
  try { return localStorage.getItem(`${PRODUCT_KEY}:${repoId || ''}`); } catch { return null; }
}

export function rememberProduct(repoId, productId) {
  try {
    if (productId) localStorage.setItem(`${PRODUCT_KEY}:${repoId || ''}`, productId);
    else localStorage.removeItem(`${PRODUCT_KEY}:${repoId || ''}`);
  } catch { /* storage unavailable: the address still carries the product */ }
}
