/**
 * Areas.jsx -- The six areas of the left-hand menu (#373). Each is a page with tabs; the tab is in the address
 * (#372). Screens that used to open from the More menu render here as pages (#374). Where a page has no editor
 * column of its own, a selected item opens in the editor drawer on the right.
 */

import { useEffect, useRef, useState } from 'react';
import { useApp, useCan } from '../AppContext';
import { InPage } from './Advanced/Panel';
import Editor from './Editor';
import { RequirementsPanel, DecisionsList } from './Sidebar';
import { PrinciplesPanel } from './Principles';
import { KanbanPanel } from './Kanban';
import { ViewsPanel } from './Views';
import { CoveragePanel, VocabulariesPanel } from './Tools';
import {
  BaselinesPanel, MetricsPanel, TraceabilityPanel, TemplatesPanel, CustomFieldsPanel, WebhooksPanel, UpdatesPanel,
  AutomationRulesPanel, DuplicateDetectorPanel,
} from './Advanced';
import { WorkflowEditor } from './WorkflowEditor';
import { WritingCheckPanel } from './WritingCheck';
import { RepoModal } from './RepoModal';
import { UsersPanel } from './UsersPanel';
import { DiagramPanel } from './DiagramPanel';
import { IterationsPanel } from './IterationsPanel';
import { OverviewPanel, RoadmapPanel, ModulesPanel, ChangeSetsPanel, QueryPanel, DecisionsPanel } from './Insight';
import { BacklogPage, IssuesPage } from './Work';
import { usePanes } from './Panes';
import { useNarrow } from '../kit';
import './Areas.css';

const stay = () => {};   // a page does not close

const TABS = {
  requirements: [['tree', 'Tree'], ['table', 'Query'], ['modules', 'Modules'], ['baselines', 'Baselines'], ['changesets', 'Change sets']],
  work: [['issues', 'Issues'], ['backlog', 'Backlog'], ['tree', 'Tree'], ['board', 'Board'], ['roadmap', 'Roadmap'], ['iterations', 'Iterations']],
  decisions: [['', 'List'], ['records', 'Options and ADRs']],
  principles: [['library', 'Library'], ['cited', 'Where cited']],
  insights: [['overview', 'Overview'], ['gate', 'Release gate'], ['coverage', 'Coverage'], ['traceability', 'Traceability'],
    ['tests', 'Test results'], ['trend', 'Trend'], ['health', 'Health'], ['views', 'Views'], ['diagrams', 'Diagrams']],
  settings: [['workflows', 'Workflows'], ['fields', 'Custom fields', 'manage_config'], ['vocabularies', 'Vocabularies', 'manage_config'],
    ['templates', 'Templates', 'manage_config'], ['automation', 'Automation'], ['webhooks', 'Webhooks', 'manage_webhooks'],
    ['writing', 'Writing check'], ['users', 'Users', 'manage_users'], ['repository', 'Repository', 'manage_repo'], ['updates', 'Updates', 'manage_server']],
};

/** The tabs of an area this role may use: a settings tab the role cannot change is left out, as the old menu did,
 * and so is one the operating mode does not support (webhooks, when everybody works in their own clone). */
function tabsFor(area, can, unavailable) {
  return (TABS[area] || []).filter(([id, , need]) => (!need || can(need)) && !unavailable.includes(id));
}
const TITLES = { requirements: 'Requirements', work: 'Work', decisions: 'Decisions', principles: 'Principles',
  insights: 'Insights', settings: 'Settings' };

function PageHeader({ area, actions, badges = {} }) {
  const { state, dispatch } = useApp();
  const can = useCan();
  const tabs = tabsFor(area, can, state.unavailable);
  return (
    <div className="page-head">
      <div className="page-title-row">
        <h1 className="page-title">{TITLES[area]}</h1>
        {state.activeProduct && <span className="page-context">{state.activeProduct.title || state.activeProduct.id}</span>}
        {actions && <div className="page-actions"><PageActions actions={actions} /></div>}
      </div>
      {tabs.length > 0 && (
        <div className="nt-tabs page-tabs" role="tablist" aria-label={`${TITLES[area]} views`}>
          {tabs.map(([id, label]) => (
            <a key={id || 'list'} role="tab" href={`#/${area}${id ? `/${id}` : ''}`} aria-selected={state.tab === id}
              onClick={e => { e.preventDefault(); dispatch({ type: 'NAVIGATE', area, tab: id }); }}>
              {label}{badges[id] ? <span className="page-tab-count">{badges[id]}</span> : null}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

/** A page with an editor drawer for whatever is selected. */
function WithEditorDrawer({ children }) {
  const { state, dispatch } = useApp();
  return (
    <div className="page-with-drawer">
      <div className="page-content"><InPage>{children}</InPage></div>
      {state.selectedUid && (
        <aside className="editor-drawer" aria-label="Editor">
          <div className="editor-drawer-head">
            <span>Editing</span>
            <button className="nt-btn nt-btn-ghost" aria-label="Close editor" onClick={() => dispatch({ type: 'DESELECT' })}>✕</button>
          </div>
          <div className="editor-drawer-body"><Editor /></div>
        </aside>
      )}
    </div>
  );
}

const LIST_WIDTH_KEY = 'groma:list-width';
const clampWidth = (w) => Math.max(240, Math.min(900, Math.round(w)));

/** A list or tree on the left and the editor on the right. The list can be widened by dragging its edge, and
 * the width is remembered (#395), so long titles can be read without opening each item. */
function ListAndEditor({ list, label }) {
  const [width, setWidth] = useState(() => {
    try { const w = Number(localStorage.getItem(LIST_WIDTH_KEY)); return w ? clampWidth(w) : null; } catch { return null; }
  });
  const panes = usePanes(label, 'Editor');
  const save = (w) => { try { localStorage.setItem(LIST_WIDTH_KEY, String(w)); } catch { /* storage unavailable */ } };
  const startDrag = (e) => {
    e.preventDefault();
    const box = e.currentTarget.parentElement.querySelector('.page-list');
    const x0 = e.clientX, w0 = box.getBoundingClientRect().width;
    let last = w0;
    const move = (ev) => { last = clampWidth(w0 + ev.clientX - x0); setWidth(last); };
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); save(last); };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };
  const key = (e) => {
    const step = e.key === 'ArrowRight' ? 24 : e.key === 'ArrowLeft' ? -24 : 0;
    if (!step) return;
    e.preventDefault();
    const box = e.currentTarget.parentElement.querySelector('.page-list');
    const next = clampWidth((width || box.getBoundingClientRect().width) + step);
    setWidth(next); save(next);
  };
  return (
    <div className="page-split">
      <section className="page-list" aria-label={label} hidden={panes.hidden(0)} style={width ? { width } : undefined}>{list}</section>
      <div className="nt-splitter page-resizer" role="separator" aria-orientation="vertical" aria-label={`Resize ${label.toLowerCase()}`}
        aria-valuenow={width || undefined} tabIndex={0} onPointerDown={startDrag} onKeyDown={key}
        onDoubleClick={() => { setWidth(null); try { localStorage.removeItem(LIST_WIDTH_KEY); } catch { /* ignore */ } }}
        title="Drag to resize (double-click to reset)" />
      <main className="page-editor" hidden={panes.hidden(1)}><Editor /></main>
      {panes.switcher}
    </div>
  );
}

/** A button that opens a short list of actions. */
function ActionMenu({ label, items }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const outside = (e) => { if (!box.current?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', outside);
    return () => document.removeEventListener('mousedown', outside);
  }, [open]);
  const onKey = (e) => {
    if (e.key === 'Escape' && open) { e.stopPropagation(); setOpen(false); box.current.querySelector('button').focus(); }
  };
  return (
    <div className="page-menu" ref={box} onKeyDown={onKey}>
      <button className="nt-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(o => !o)}>{label} ▾</button>
      {open && (
        <div className="nt-menu page-menu-list" role="menu" aria-label={label}>
          {items.map(([name, run]) => <button key={name} role="menuitem" onClick={() => { setOpen(false); run(); }}>{name}</button>)}
        </div>
      )}
    </div>
  );
}

/** The buttons at the top of a page. ``[name, run]`` is a button, ``[name, [...]]`` a menu. In a narrow window they
 * all go into one menu, so the page itself keeps the space. */
function PageActions({ actions }) {
  const narrow = useNarrow();
  if (!actions?.length) return null;
  if (narrow) return <ActionMenu label="Actions" items={actions.flatMap(a => (Array.isArray(a[1]) ? a[1] : [a]))} />;
  return actions.map(([name, run]) => (Array.isArray(run)
    ? <ActionMenu key={name} label={name} items={run} />
    : <button key={name} className="nt-btn" onClick={run}>{name}</button>));
}

function RequirementsArea({ open }) {
  const { state, dispatch } = useApp();
  const can = useCan();
  const go = (tab) => dispatch({ type: 'NAVIGATE', area: 'requirements', tab });
  const actions = [
    ['Validate', () => open('_showValidation')],
    ['Export', () => open('_showExport')],
    ...(can('write') ? [['Import', () => open('_showImport')], ['Bulk edit', () => open('_showBulk')]] : []),
    ['Check', [['Writing check', () => go('writing')], ['Duplicates', () => go('duplicates')]]],
  ];
  const tab = state.tab;
  return (
    <div className="area">
      <PageHeader area="requirements" actions={actions} />
      {tab === 'tree' && <ListAndEditor label="Requirement tree" list={<RequirementsPanel family="requirement" />} />}
      {tab === 'table' && <WithEditorDrawer><QueryPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'modules' && <WithEditorDrawer><ModulesPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'baselines' && <WithEditorDrawer><BaselinesPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'changesets' && <WithEditorDrawer><ChangeSetsPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'writing' && <WithEditorDrawer><WritingCheckPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'duplicates' && <WithEditorDrawer><DuplicateDetectorPanel onClose={stay} /></WithEditorDrawer>}
    </div>
  );
}

function WorkArea({ open }) {
  const { state } = useApp();
  const can = useCan();
  const actions = can('write') ? [['Import', () => open('_showImport')], ['Bulk edit', () => open('_showBulk')]] : null;
  const tab = state.tab;
  return (
    <div className="area">
      <PageHeader area="work" actions={actions} />
      {tab === 'issues' && <IssuesPage />}
      {tab === 'backlog' && <BacklogPage />}
      {tab === 'tree' && <ListAndEditor label="Work tree" list={<RequirementsPanel family="work" />} />}
      {tab === 'board' && <WithEditorDrawer><KanbanPanel /></WithEditorDrawer>}
      {tab === 'roadmap' && <WithEditorDrawer><RoadmapPanel onClose={stay} /></WithEditorDrawer>}
      {tab === 'iterations' && <WithEditorDrawer><IterationsPanel onClose={stay} /></WithEditorDrawer>}
    </div>
  );
}

function DecisionsArea() {
  const { state } = useApp();
  return (
    <div className="area">
      <PageHeader area="decisions" />
      {state.tab === 'records'
        ? <WithEditorDrawer><DecisionsPanel onClose={stay} /></WithEditorDrawer>
        : <ListAndEditor label="Decision list" list={<DecisionsList />} />}
    </div>
  );
}

function PrinciplesArea() {
  const { state } = useApp();
  return (
    <div className="area">
      <PageHeader area="principles" />
      {state.tab === 'library' && <ListAndEditor label="Principle library" list={<PrinciplesPanel />} />}
      {state.tab === 'cited' && <WithEditorDrawer><ViewsPanel onClose={stay} initial="principles" only /></WithEditorDrawer>}
    </div>
  );
}

function InsightsArea({ open }) {
  const { state } = useApp();
  const actions = [['Validate now', () => open('_showValidation')], ['Export', () => open('_showExport')]];
  return (
    <div className="area">
      <PageHeader area="insights" actions={actions} />
      {/* One level of tabs, each view once (#394). */}
      {state.tab === 'overview' && <WithEditorDrawer><OverviewPanel onClose={stay} view="overview" /><MetricsPanel onClose={stay} headlines={false} /></WithEditorDrawer>}
      {state.tab === 'gate' && <WithEditorDrawer><OverviewPanel onClose={stay} view="gate" /></WithEditorDrawer>}
      {state.tab === 'coverage' && <WithEditorDrawer><CoveragePanel onClose={stay} /><OverviewPanel onClose={stay} view="coverage" /></WithEditorDrawer>}
      {state.tab === 'tests' && <WithEditorDrawer><OverviewPanel onClose={stay} view="tests" /></WithEditorDrawer>}
      {state.tab === 'trend' && <WithEditorDrawer><OverviewPanel onClose={stay} view="trend" /></WithEditorDrawer>}
      {state.tab === 'health' && <WithEditorDrawer><OverviewPanel onClose={stay} view="health" /></WithEditorDrawer>}
      {state.tab === 'traceability' && <WithEditorDrawer><TraceabilityPanel onClose={stay} /></WithEditorDrawer>}
      {state.tab === 'views' && <WithEditorDrawer><ViewsPanel onClose={stay} /></WithEditorDrawer>}
      {state.tab === 'diagrams' && <WithEditorDrawer><DiagramPanel onClose={stay} /></WithEditorDrawer>}
    </div>
  );
}

function SettingsArea() {
  const { state } = useApp();
  const can = useCan();
  // a tab this role may not use (an old link, say) shows the first one it may
  const tab = tabsFor('settings', can, state.unavailable).some(([id]) => id === state.tab) ? state.tab : 'workflows';
  return (
    <div className="area">
      <PageHeader area="settings" />
      <WithEditorDrawer>
        {tab === 'workflows' && <WorkflowEditor onClose={stay} />}
        {tab === 'fields' && <CustomFieldsPanel onClose={stay} />}
        {tab === 'vocabularies' && <VocabulariesPanel onClose={stay} />}
        {tab === 'templates' && <TemplatesPanel onClose={stay} />}
        {tab === 'automation' && <AutomationRulesPanel onClose={stay} />}
        {tab === 'webhooks' && <WebhooksPanel onClose={stay} />}
        {tab === 'writing' && <WritingCheckPanel onClose={stay} initialTab="settings" />}
        {tab === 'users' && <UsersPanel onClose={stay} />}
        {tab === 'repository' && <RepoModal onClose={stay} />}
        {tab === 'updates' && <UpdatesPanel onClose={stay} />}
      </WithEditorDrawer>
    </div>
  );
}

export default function AreaPage({ open }) {
  const { state } = useApp();
  switch (state.area) {
    case 'work': return <WorkArea open={open} />;
    case 'decisions': return <DecisionsArea />;
    case 'principles': return <PrinciplesArea />;
    case 'insights': return <InsightsArea open={open} />;
    case 'settings': return <SettingsArea />;
    default: return <RequirementsArea open={open} />;
  }
}
