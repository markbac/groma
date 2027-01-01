/**
 * AppContext.jsx
 * Global state: products, selection, enums, workflow, templates, panels, theme. Also toast(), which shows the kit's message.
 */

import { createContext, useCallback, useContext, useReducer, useMemo, useRef } from 'react';
import { showToast } from './kit';
import { DEFAULT_TAB, parseRoute } from './route';
import { hasUnsaved, mayLeave } from './unsaved';
import { UnsavedHost } from './components/UnsavedHost';

// The page comes from the address (#372): area, tab, selected item and editor tab.
const start = typeof window !== 'undefined' ? parseRoute(window.location.hash, window.location.search) : parseRoute();

const initialState = {
  products: [], activeProduct: null, activeVariant: null,
  enums: {}, workflow: null, hierarchy: null, templates: [],
  permissions: null, role: null, operatingMode: null, unavailable: [],
  selectedUid: start.item, selectedType: start.item ? start.type : null,
  area: start.area, tab: start.tab, editorTab: start.editorTab, routeProduct: start.product,
  dirtyUids: new Set(),
  selections: 0,        // counts selections, so choosing the open item again still counts
  searchQuery: '',
  _showValidation: false, _showExport: false, _showCoverage: false,
  _showBulk: false, _showGlobalCommit: false, _showVocabularies: false,
  _showBaselines: false, _showMetrics: false, _showImport: false,
  _showWorkflow: false, _showTemplates: false, _showTraceability: false,
  _showCmdPalette: false, _showCustomFields: false, _showWebhooks: false,
  _showHelp: false, _showWorkflowEditor: false, _showWritingCheck: false,
  _lastCommit: 0,
  theme: 'dark',
};

// A drawer belongs to the page it was opened on (#446).
const closePanels = (state) => Object.fromEntries(Object.entries(state).map(([k, v]) => [k, k.startsWith('_show') ? false : v]));

/** Whether ``action`` closes the item being edited: another item, page or product takes its place. */
function closesEditor(state, action) {
  if (!state.selectedUid || !['SELECT', 'DESELECT', 'NAVIGATE', 'ROUTE', 'SET_ACTIVE_PRODUCT'].includes(action.type)) return false;
  const next = reducer(state, action);
  return next.selectedUid !== state.selectedUid || next.area !== state.area || next.tab !== state.tab
    || next.activeProduct?.id !== state.activeProduct?.id;
}

function reducer(state, action) {
  switch (action.type) {
    case 'SET_PRODUCTS':      return { ...state, products: action.payload };
    case 'SET_ACTIVE_PRODUCT':return { ...state, activeProduct: action.payload,
                                       selectedUid: action.keepSelection ? state.selectedUid : null,
                                       selectedType: action.keepSelection ? state.selectedType : null };
    case 'SET_ACTIVE_VARIANT':return { ...state, activeVariant: action.payload };
    case 'SET_ENUMS':         return { ...state, enums: action.payload };
    case 'SET_WORKFLOW':      return { ...state, workflow: action.payload };
    case 'SET_HIERARCHY':     return { ...state, hierarchy: action.payload };
    case 'SET_PERMISSIONS':   return { ...state, permissions: action.payload.permissions, role: action.payload.role,
                                       operatingMode: action.payload.operating_mode ?? null,
                                       unavailable: action.payload.unavailable ?? [] };
    case 'SET_TEMPLATES':     return { ...state, templates: action.payload };
    case 'SELECT':            return { ...state, selectedUid: action.uid, selectedType: action.artefactType, selections: state.selections + 1,
                                       editorTab: action.uid === state.selectedUid ? state.editorTab : null };
    case 'DESELECT':          return { ...state, selectedUid: null, selectedType: null };
    case 'NAVIGATE': {
      // Go to an area (and tab). The selection is kept only when asked, or when the item is opened at the same time.
      const area = action.area ?? state.area;
      const tab = action.tab ?? (area === state.area && !action.area ? state.tab : DEFAULT_TAB[area]);
      const keep = action.keepSelection || action.uid;
      const moved = area !== state.area || tab !== state.tab;
      return { ...(moved ? closePanels(state) : state), area, tab, editorTab: action.editorTab ?? null,
        selectedUid: keep ? (action.uid ?? state.selectedUid) : null,
        selectedType: keep ? (action.artefactType ?? state.selectedType) : null };
    }
    case 'ROUTE':             // the address changed (Back, Forward, a pasted link)
      return { ...closePanels(state), area: action.route.area, tab: action.route.tab, editorTab: action.route.editorTab,
        selectedUid: action.route.item, selectedType: action.route.item ? action.route.type : null };
    case 'SET_EDITOR_TAB':    return { ...state, editorTab: action.payload };
    case 'MARK_DIRTY': {
      return { ...state, dirtyUids: new Set([...state.dirtyUids, action.uid]) };
    }
    case 'MARK_CLEAN': {
      const next = new Set(state.dirtyUids); next.delete(action.uid);
      return { ...state, dirtyUids: next };
    }
    case 'SET_THEME':     return { ...state, theme: action.payload };
    case 'SET_SEARCH':    return { ...state, searchQuery: action.payload };
    case 'COMMITTED':     return { ...state, _lastCommit: Date.now() };
    case 'TOGGLE_PANEL':  return { ...state, [action.key]: action.value };
    case 'CLOSE_PANELS':  return closePanels(state);
    default: return state;
  }
}

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [state, apply] = useReducer(reducer, initialState);
  const latest = useRef(state);
  latest.current = state;
  // Every way out of an edited item goes through here, so none of them can lose the edit silently (#422).
  const dispatch = useCallback((action) => {
    if (!hasUnsaved() || !closesEditor(latest.current, action)) { apply(action); return; }
    mayLeave().then(ok => { if (ok) apply(action); });
  }, []);
  const toast = useMemo(() => {
    const fn = (message, kind, duration) => showToast(message, kind, duration);
    // Convenience helpers: toast.success(msg), toast.error(msg), ...
    for (const kind of ['success', 'error', 'info', 'warn']) {
      fn[kind] = (message, duration) => fn(message, kind, duration);
    }
    return fn;
  }, []);
  return (
    <AppContext.Provider value={{ state, dispatch, toast }}>
      {children}
      <UnsavedHost />
    </AppContext.Provider>
  );
}

export function useApp() {
  return useContext(AppContext);
}

/**
 * can(action): whether the signed-in role may do ``action`` (read, write, delete, manage_workflow, manage_lint,
 * manage_config, manage_repo, manage_modules, manage_webhooks, manage_users, manage_server). The server is what enforces this;
 * the UI only hides what would be refused. Until /permissions has answered everything is shown.
 */
export function useCan() {
  const { state } = useContext(AppContext);
  const granted = state.permissions;
  return (action) => granted === null || granted === undefined || granted.includes(action);
}
