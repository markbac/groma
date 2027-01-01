/**
 * App.jsx -- Root component.
 * Startup data, the page address (#372), the left-hand menu and area pages (#373), theme, Ctrl+K, and the
 * drawers for quick tasks (#374).
 */

import ErrorBoundary from './components/ErrorBoundary.jsx';
import { useEffect, useRef, useState, useCallback } from 'react';
import { AppProvider, useApp } from './AppContext';
import Header from './components/Header';
import Nav from './components/Nav';
import AreaPage from './components/Areas';
import { HelpPanel } from './components/Help';
import { ValidationPanel, ExportPanel } from './components/Panels';
import { BulkUpdatePanel, GlobalCommitModal } from './components/Tools';
import { ImportPanel, CmdPalette, WorkflowPanel } from './components/Advanced';
import { LoginModal } from './components/LoginModal';
import { TextPromptHost } from './components/TextPrompt';
import { InboxPanel } from './components/Insight';
import { api } from './api';
import { NewItemHost } from './components/NewItem';
import { createNew, fromTemplate } from './createItem';
import { hasUnsaved, mayLeave } from './unsaved';
import { buildRoute, goRef, parseRoute, rememberedProduct, rememberProduct } from './route';
import './index.css';

// Whether the page was opened with an area in its address (a link or a reload), before the app rewrites it.
const openedWithRoute = typeof window !== 'undefined'
  && (/^#\/?[a-z]/.test(window.location.hash) || /[?&]uid=/.test(window.location.search));

// A short link (#/go/CL-FR-1) to open once the app has started. Kept for this tab until it resolves, so it
// still opens after the sign-in page reloads the app.
const GO_KEY = 'groma:go';
const startGoRef = (() => {
  if (typeof window === 'undefined') return null;
  const ref = goRef(window.location.hash);
  try {
    if (ref) sessionStorage.setItem(GO_KEY, ref);
    return ref || sessionStorage.getItem(GO_KEY);
  } catch { return ref; }
})();
const GO_TAB = { requirements: 'tree', work: 'issues', principles: 'library', decisions: '' };

function AppShell() {
  const { state, dispatch, toast } = useApp();
  const [gitStatus, setGitStatus] = useState(null);

  const toggle = useCallback((key, val = true) =>
    dispatch({ type: 'TOGGLE_PANEL', key, value: val }), [dispatch]);

  // Server answered 401: show the login dialog.
  useEffect(() => {
    const onUnauthorized = () => toggle('_showLogin');
    window.addEventListener('groma:unauthorized', onUnauthorized);
    return () => window.removeEventListener('groma:unauthorized', onUnauthorized);
  }, [toggle]);

  // ── Theme: follow the UI kit (nt.js), which sets data-theme on <html> ──
  useEffect(() => {
    const follow = () => dispatch({ type: 'SET_THEME', payload: document.documentElement.dataset.theme === 'light' ? 'light' : 'dark' });
    follow();
    window.addEventListener('nt-theme-change', follow);
    return () => window.removeEventListener('nt-theme-change', follow);
  }, [dispatch]);

  // About (the Neutralino mark in the header) shows the version from <meta name="nt-app-version">.
  useEffect(() => {
    api.version().then(v => {
      const meta = document.querySelector('meta[name="nt-app-version"]');
      if (meta && v?.tool_version) meta.content = v.tool_version;
    }).catch(() => {});
  }, []);

  // ── Startup: load all data ──────────────────────────────────────────────
  useEffect(() => {
    Promise.all([
      api.products.list(),
      api.enums.all(),
      api.config.get(),
      api.workflow.get().catch(() => null),
      api.permissions().catch(() => null),
      api.hierarchy.get().catch(() => null),
      api.templates.list().catch(() => []),
      api.customFields.schema().catch(() => []),
    ]).then(([products, enums, config, workflow, permissions, hierarchy, templates, customFieldSchema]) => {
      dispatch({ type: 'SET_PRODUCTS',  payload: products });
      dispatch({ type: 'SET_ENUMS',     payload: { ...enums, _customFieldSchema: customFieldSchema, _current_user: localStorage.getItem('groma:username') || 'user' } });
      dispatch({ type: 'SET_WORKFLOW',  payload: workflow });
      if (permissions) dispatch({ type: 'SET_PERMISSIONS', payload: permissions });
      dispatch({ type: 'SET_HIERARCHY', payload: hierarchy });
      dispatch({ type: 'SET_TEMPLATES', payload: templates });

      // Active product: the one in the address, else the last one used here, else the configured default,
      // else the only one (#372).
      repoId.current = config?.repo_id || '';
      const wanted = state.routeProduct || rememberedProduct(repoId.current) || config?.ui?.default_product;
      const p = products.find(x => x.id === wanted) || (products.length === 1 ? products[0] : null);
      if (p) dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: p, keepSelection: true });
      productsReady.current = true;
      // An address with no page in it opens on the repository's own area (#388): Work for an agile repository.
      const area = config?.ui?.default_area;
      if (area && area !== state.area && !openedWithRoute) dispatch({ type: 'NAVIGATE', area });

      // Theme: the UI kit (nt.js) owns light/dark and the Appearance panel. Carry over a choice made
      // with groma's old toggle once, else start from the repository's ui.theme if it has one.
      const oldTheme = localStorage.getItem('groma:theme');
      const hasKitPrefs = !!localStorage.getItem('nt-ui-prefs');
      const startTheme = oldTheme || config?.ui?.theme;
      if (window.NT && !hasKitPrefs && ['light', 'dark', 'system'].includes(startTheme)) window.NT.set({ mode: startTheme });
      if (oldTheme) localStorage.removeItem('groma:theme');
    }).catch(err => {
      if (err?.status === 401) return;    // not signed in yet: the sign-in panel opens, which says all there is to say
      toast('Could not connect to Groma server: ' + err.message, 'error', 8000);
    });
  }, []);

  // ── Page address (#372): the state writes the address; Back, Forward and pasted links write the state ──
  const repoId = useRef('');
  const productsReady = useRef(false);
  const last = useRef(null);
  useEffect(() => {
    const route = { area: state.area, tab: state.tab, item: state.selectedUid, type: state.selectedType,
      editorTab: state.editorTab, product: state.activeProduct?.id || (productsReady.current ? null : state.routeProduct) };
    const hash = buildRoute(route);
    const url = `${window.location.pathname}${hash}`;
    if (window.location.search || !last.current) {
      window.history.replaceState({}, '', url);           // first load, or an old ?uid= link: no extra history entry
    } else if (hash !== window.location.hash) {
      const prev = last.current;
      const newPage = prev.area !== route.area || prev.tab !== route.tab || prev.item !== route.item;
      if (newPage) window.history.pushState({}, '', url); else window.history.replaceState({}, '', url);
    }
    last.current = route;
  }, [state.area, state.tab, state.selectedUid, state.selectedType, state.editorTab, state.activeProduct?.id]);
  // ── Short links: look the ID up and open the item (#/go/CL-FR-1, or /go/CL-FR-1 on the server) ──
  const openRef = useCallback((ref) => {
    // Swap the #/go/ address for the page that is open, so Back does not land on the short link again.
    if (goRef(window.location.hash) && last.current) window.history.replaceState({}, '', `${window.location.pathname}${buildRoute(last.current)}`);
    api.lookup(ref).then(found => {
      try { sessionStorage.removeItem(GO_KEY); } catch { /* storage blocked */ }
      dispatch({ type: 'NAVIGATE', area: found.area, tab: GO_TAB[found.area], uid: found.uid, artefactType: found.type });
    }).catch(err => {
      if (err?.status === 401) return;               // the sign-in page opens; the link is kept for after it
      try { sessionStorage.removeItem(GO_KEY); } catch { /* storage blocked */ }
      toast(`No item has the ID ${ref}`, 'error', 6000);
    });
  }, [dispatch, toast]);
  useEffect(() => { if (startGoRef) openRef(startGoRef); }, [openRef]);
  useEffect(() => {
    const onPop = async () => {
      // Back or Forward out of an edited item: ask, and put the address back when the answer is to stay (#422).
      if (hasUnsaved() && last.current) {
        const to = parseRoute(window.location.hash, ''), from = last.current;
        const closes = goRef(window.location.hash) || to.item !== from.item || to.area !== from.area || to.tab !== from.tab
          || (to.product && to.product !== from.product);
        if (closes && !await mayLeave()) {
          const hash = buildRoute(from);
          if (window.location.hash !== hash) window.history.pushState({}, '', `${window.location.pathname}${hash}`);
          return;
        }
      }
      const ref = goRef(window.location.hash);       // a short link typed or pasted while the app is open
      if (ref) { openRef(ref); return; }
      const route = parseRoute(window.location.hash, '');
      last.current = { ...route, product: route.product };
      dispatch({ type: 'ROUTE', route });
      if (route.product && route.product !== state.activeProduct?.id) {
        const p = state.products.find(x => x.id === route.product);
        if (p) dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: p, keepSelection: true });
      }
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, [state.products, state.activeProduct?.id, openRef]);
  useEffect(() => {
    if (productsReady.current) rememberProduct(repoId.current, state.activeProduct?.id);
  }, [state.activeProduct?.id]);

  const [menuOpen, setMenuOpen] = useState(false);

  // ── Global Ctrl+K and ? ──────────────────────────────────────────────────
  useEffect(() => {
    const handler = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        toggle('_showCmdPalette', !state._showCmdPalette);
      }
      if (e.key === 'Escape' && state._showCmdPalette) {
        toggle('_showCmdPalette', false);
      }
      // ? key opens help (when not typing in an input)
      if (e.key === '?' && !document.activeElement?.closest('input, textarea, select, [contenteditable="true"]')) {
        toggle('_showHelp', !state._showHelp);
      }
      // Escape closes the editor drawer on pages that show it beside the content
      if (e.key === 'Escape' && state.selectedUid && !document.querySelector('dialog[open]')
          && !(state.area === 'requirements' && state.tab === 'tree') && state.area !== 'decisions'
          && !(state.area === 'principles' && state.tab === 'library')) {
        dispatch({ type: 'DESELECT' });
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [state._showCmdPalette, state._showHelp, state.selectedUid, state.area, state.tab, toggle]);

  // Anything that was refused because of uncommitted files can open the commit dialog (#420).
  // Always asks git: the count in the header can be some seconds old (#420).
  const openCommit = useCallback(() => api.git.status()
    .then(s => { setGitStatus(s); toggle('_showGlobalCommit'); }).catch(err => toast(err.message, 'error')), [toggle, toast]);
  useEffect(() => {
    window.addEventListener('groma:commit', openCommit);
    return () => window.removeEventListener('groma:commit', openCommit);
  }, [openCommit]);

  const handleGlobalCommitDone = () => {
    api.git.status().then(setGitStatus).catch(() => {});
  };

  return (
    <div className="app-shell">
      <Header
        onHelp={() => toggle('_showHelp')}
        onLogin={() => toggle('_showLogin')}
        onInbox={() => toggle('_showInbox')}
        onSearch={() => toggle('_showCmdPalette')}
        onMenu={() => setMenuOpen(o => !o)} menuOpen={menuOpen}
        onGlobalCommit={openCommit}
      />
      <div className="app-main">
        <Nav open={menuOpen} onClose={() => setMenuOpen(false)}
          onHelp={() => toggle('_showHelp')} onInbox={() => toggle('_showInbox')} onLogin={() => toggle('_showLogin')} />
        <ErrorBoundary scope="page" onReset={() => dispatch({ type: 'NAVIGATE', area: state.area })}>
          <AreaPage open={(key) => toggle(key)} />
        </ErrorBoundary>
      </div>

      {/* Drawers for quick tasks: a crash in one closes them instead of blanking the app */}
      <ErrorBoundary scope="panel" onReset={() => dispatch({ type: 'CLOSE_PANELS' })}>
      {state._showInbox        && <InboxPanel        onClose={() => toggle('_showInbox',        false)} />}
      {state._showLogin        && <LoginModal        onClose={() => toggle('_showLogin',        false)} />}
      {state._showHelp         && <HelpPanel initialTab={state._showHelp === 'templates' ? 'templates' : 'help'}
        onClose={() => toggle('_showHelp', false)}
        onApplyTemplate={async t => { const item = await createNew(fromTemplate(t), { dispatch, toast, hierarchy: state.hierarchy, hasProduct: !!state.activeProduct, product: state.activeProduct?.id }); if (item) toggle('_showHelp', false); }} />}
      {state._showValidation   && <ValidationPanel   onClose={() => toggle('_showValidation',   false)} />}
      {state._showExport       && <ExportPanel        onClose={() => toggle('_showExport',        false)} />}
      {state._showBulk         && <BulkUpdatePanel    onClose={() => toggle('_showBulk',         false)} onDone={handleGlobalCommitDone} />}
      {state._showWorkflow     && <WorkflowPanel      onClose={() => toggle('_showWorkflow',     false)} />}
      {state._showImport       && <ImportPanel        onClose={() => toggle('_showImport',       false)} onDone={() => window.location.reload()} />}
      {state._showCmdPalette   && (
        <CmdPalette
          onClose={() => toggle('_showCmdPalette', false)}
          onSelect={(uid, type) => {
            // Open the item in its own area: decisions and principles have theirs; the rest open where you are.
            if (type === 'decision' || type === 'tbd') dispatch({ type: 'NAVIGATE', area: 'decisions', uid, artefactType: 'decision' });
            else if (type === 'principle') dispatch({ type: 'NAVIGATE', area: 'principles', tab: 'library', uid, artefactType: 'principle' });
            else dispatch({ type: 'SELECT', uid, artefactType: type });
            toggle('_showCmdPalette', false);
          }}
          onNavigate={(area, tab) => { dispatch({ type: 'NAVIGATE', area, tab }); toggle('_showCmdPalette', false); }}
        />
      )}
      {state._showGlobalCommit && (
        <GlobalCommitModal
          staged={gitStatus?.staged || []}
          items={gitStatus?.items || []}
          onClose={() => toggle('_showGlobalCommit', false)}
          onDone={handleGlobalCommitDone}
        />
      )}
      </ErrorBoundary>

      <NewItemHost />
      <TextPromptHost />
    </div>
  );
}

export default function App() {
  return (
    <AppProvider>
      <AppShell />
    </AppProvider>
  );
}
