import { describe, it, expect, vi, afterEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { useEffect, useState } from 'react';
import { AppProvider, useApp } from '../AppContext';
import { ChangeSetsPanel, DecisionsPanel, OverviewPanel, QueryPanel, suggest } from '../components/Insight';
import { approveBlocker } from '../components/ItemInsight';
import { IterationsPanel } from '../components/IterationsPanel';
import { RequirementsPanel, DecisionsList } from '../components/Sidebar';
import { ExportPanel, ValidationPanel } from '../components/Panels';
import { GlobalCommitModal, bulkStatuses } from '../components/Tools';
import { WorkflowStateWidget } from '../components/Editor';
import { HelpPanel } from '../components/Help';
import { UsersPanel } from '../components/UsersPanel';
import Nav from '../components/Nav';
import { progress } from '../labels';
import { approvalStale } from '../workflow';

const json = (body, status = 200) => Promise.resolve({
  ok: status < 400, status, statusText: 'x', headers: { get: () => 'application/json' }, json: () => Promise.resolve(body),
});
function mockApi(routes) {
  global.fetch = vi.fn((url, opts = {}) => {
    const hit = Object.entries(routes).find(([key]) => `${opts.method || 'GET'} ${url}`.startsWith(key));
    return hit ? (typeof hit[1] === 'function' ? hit[1](opts, url) : json(hit[1])) : json([]);
  });
}
const asked = (prefix) => global.fetch.mock.calls.map(c => c[0]).filter(u => u.startsWith(prefix));

const HIERARCHY = {
  types: { functional: { label: 'Functional requirement', family: 'requirement', workflow: 'formal' }, story: { label: 'Story', family: 'work', workflow: 'agile' } },
  workflows: {
    formal: { states: [{ id: 'draft', label: 'Draft' }, { id: 'in_review', label: 'In Review' }, { id: 'reviewed', label: 'Reviewed' }, { id: 'approved', label: 'Approved' }],
      transitions: { draft: ['in_review'], in_review: ['reviewed', 'draft'], reviewed: ['approved'], approved: [] } },
    agile: { states: [{ id: 'backlog', label: 'Backlog' }, { id: 'done', label: 'Done', terminal: true }], transitions: { backlog: ['done'], done: [] } },
  },
};
const P1 = { id: 'p1', title: 'Bike light' };
function Setup({ mode = 'local', product = P1, children }) {
  const { dispatch } = useApp();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    dispatch({ type: 'SET_PRODUCTS', payload: [P1, { id: 'p2', title: 'Lock' }] });
    dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: product });
    dispatch({ type: 'SET_HIERARCHY', payload: HIERARCHY });
    dispatch({ type: 'SET_PERMISSIONS', payload: { permissions: ['read', 'write', 'delete', 'manage_users'], role: 'admin', operating_mode: mode } });
    setReady(true);
  }, []);
  return ready ? children : null;
}
const ui = (el, props) => render(<AppProvider><Setup {...props}>{el}</Setup></AppProvider>);
afterEach(() => vi.restoreAllMocks());

describe('Uncommitted files (#420)', () => {
  it('are listed by name, with deleted ones marked', () => {
    ui(<GlobalCommitModal onClose={() => {}} items={[
      { uid: 'u1', id: 'FR-1', title: 'Blink', kind: 'requirement', state: 'modified', path: 'requirements/u1.yaml' },
      { uid: 'file:products/p1/_product.yaml', id: null, title: 'Product: Bike light', kind: 'file', state: 'new', path: 'products/p1/_product.yaml' },
      { uid: 'file:x', id: null, title: 'FR-9 Gone', kind: 'file', state: 'deleted', path: 'x' }]} />);
    expect(screen.getByLabelText('Commit Product: Bike light')).toBeChecked();
    expect(screen.getByText('Deleted')).toBeInTheDocument();
    expect(screen.queryByText(/^file:/)).toBeNull();
  });
  it('that stop a change set are named, with a way to commit them', async () => {
    mockApi({ 'POST /changesets': () => json({ detail: { message: 'Commit or discard your changes before starting a change set: Product: Bike light' } }, 409) });
    vi.spyOn(window, 'prompt').mockReturnValue('ECR-1');
    const commit = vi.fn();
    window.addEventListener('groma:commit', commit);
    ui(<ChangeSetsPanel onClose={() => {}} />);
    fireEvent.click(await screen.findByText('+ Start change set'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Product: Bike light');
    fireEvent.click(screen.getByRole('button', { name: 'Commit changes' }));
    expect(commit).toHaveBeenCalled();
    window.removeEventListener('groma:commit', commit);
  });
});

describe('Release gate (#421, #447)', () => {
  it('says what it checked, also when it passes', async () => {
    mockApi({ 'GET /gate': { ready: true, count: 0, findings: [], checks: [
      { code: 'suspect_link', label: 'No suspect links', required: true, count: 0, detail: '' },
      { code: 'not_approved', label: 'Requirements are approved', required: false, count: 0, detail: '0 of 4 requirements approved (not required)' }] },
    'GET /overview': { baselines: [] } });
    ui(<OverviewPanel onClose={() => {}} view="gate" />);
    const list = await screen.findByRole('list', { name: 'What was checked' });
    expect(within(list).getByText('Passed')).toBeInTheDocument();
    expect(within(list).getByText('Not required')).toBeInTheDocument();
    expect(list).toHaveTextContent('0 of 4 requirements approved');
  });
});

describe('Approval (#423)', () => {
  const wf = HIERARCHY.workflows.formal;
  it('says what is needed first', () => {
    expect(approveBlocker({ draft: { status: 'draft' }, moves: [{ to: 'in_review' }], wf })).toBe('Move it to Reviewed first, then approve it.');
    expect(approveBlocker({ draft: { status: 'reviewed' }, moves: [{ to: 'approved', problem: 'Add a rationale' }], wf })).toBe('Add a rationale');
    expect(approveBlocker({ draft: { status: 'reviewed' }, moves: [{ to: 'approved' }], wf })).toBe('');
    expect(approveBlocker({ draft: { status: 'approved' }, moves: [], wf })).toBe('');
  });
  it('is out of date when the content hash moved on', () => {
    const approval = { status: 'approved', signed_hash: 'h1' };
    expect(approvalStale({ approval, content_hash: 'h1' })).toBe(false);
    expect(approvalStale({ approval, content_hash: 'h2' })).toBe(true);
    expect(approvalStale({ approval: {}, content_hash: 'h2' })).toBe(false);
  });
});

describe('The chosen product (#427)', () => {
  it('scopes decisions and queries, with All products as a choice', async () => {
    mockApi({ 'GET /query/fields': {}, 'GET /query?': { count: 0, results: [] } });
    const { unmount } = ui(<DecisionsPanel onClose={() => {}} />);
    await waitFor(() => expect(asked('/decisions')).toEqual(['/decisions?product=p1']));
    fireEvent.change(screen.getByLabelText('Show items of'), { target: { value: 'all' } });
    await waitFor(() => expect(asked('/decisions').at(-1)).toBe('/decisions?'));
    unmount();
    ui(<QueryPanel onClose={() => {}} />);
    fireEvent.click(screen.getByText('Run'));
    await waitFor(() => expect(asked('/query?')).toEqual(['/query?q=&product=p1&family=requirement']));
  });
  it('scopes the menu counts to what the pages list', async () => {
    mockApi({ 'GET /work/issues?product=p1': { issues: [{ uid: 'i', status: 'reported' }], converted: [] } });
    ui(<Nav onClose={() => {}} />);
    await waitFor(() => expect(asked('/work/issues')).toContain('/work/issues?product=p1'));
    expect(asked('/decisions').at(-1)).toBe('/decisions?status=proposed&product=p1');
  });
  it('is where an export starts', () => {
    mockApi({});
    ui(<ExportPanel onClose={() => {}} />);
    expect(screen.getByLabelText('Product')).toHaveValue('p1');
    expect(screen.getByRole('option', { name: 'All products' })).toBeInTheDocument();
  });
});

describe('Progress (#428)', () => {
  it('explains what the percentage counts', () => {
    expect(progress({ progress_pct: 40, done_estimate: 8, total_estimate: 20 })).toMatch(/^40%: 8 of 20 points are done/);
    expect(progress({ progress_pct: 50, done_items: 1, total_items: 2, total_estimate: 0 })).toMatch(/1 of 2 items are done.*items are counted/);
  });
});

describe('Iterations (#429, #430, #431)', () => {
  const list = [{ id: 's1', title: 'First', methodology: 'scrum', status: 'planned' }, { id: 's2', title: 'Second', methodology: 'waterfall', status: 'active', capacity_story_points: 10 }];
  const metrics = { total_requirements: 3, done: 1, in_progress: 1, not_started: 1, cancelled: 0, done_points: 5, total_points: 13, completion_percentage: 33 };
  it('keeps the saved iteration open', async () => {
    mockApi({ 'GET /iterations/': metrics, 'GET /iterations': list, 'POST /iterations': {} });
    ui(<IterationsPanel onClose={() => {}} />);
    fireEvent.click(await screen.findByRole('button', { name: /Second/ }));
    expect(screen.getByLabelText('Gate date')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save iteration' }));
    await waitFor(() => expect(asked('/iterations').filter(u => u === '/iterations').length).toBe(3));
    expect(screen.getByLabelText('ID')).toHaveValue('s2');
    const shown = await screen.findByRole('region', { name: 'Progress' });
    expect(shown).toHaveTextContent('In progress: 1');
    expect(shown).toHaveTextContent('5 of 13 done, against a capacity of 10 3 over capacity');
  });
  it('refuses an end before the start, and a new one starts empty', async () => {
    mockApi({ 'GET /iterations/': metrics, 'GET /iterations': [{ ...list[0], start_date: '2027-01-04', end_date: '2027-01-15' }] });
    ui(<IterationsPanel onClose={() => {}} />);
    fireEvent.change(await screen.findByLabelText('End date'), { target: { value: '2027-01-01' } });
    expect(screen.getByRole('alert')).toHaveTextContent('before the start date');
    expect(screen.getByRole('button', { name: 'Save iteration' })).toBeDisabled();
    fireEvent.click(screen.getByText('+ New'));
    expect(screen.getByLabelText('Start date')).toHaveValue('');
    expect(screen.queryByLabelText('Gate date')).toBeNull();
    expect(screen.queryByRole('region', { name: 'Progress' })).toBeNull();
  });
  it('says so when there are none', async () => {
    mockApi({ 'GET /iterations': [] });
    ui(<IterationsPanel onClose={() => {}} />);
    expect(await screen.findByText(/No iterations yet/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save iteration' })).toBeNull();
  });
});

describe('Status choices (#438)', () => {
  it('bulk edit offers only what every ticked item can do', () => {
    const state = { hierarchy: HIERARCHY };
    const rows = [{ req_type: 'functional', status: 'draft' }, { req_type: 'functional', status: 'in_review' }];
    expect(bulkStatuses(rows, state).filter(s => s.ok).map(s => s.id)).toEqual(['draft', 'in_review']);
    expect(bulkStatuses(rows, state).map(s => s.id)).not.toContain('backlog');
    expect(bulkStatuses([], state)).toEqual([]);
  });
  it('a move that is not saved says so and can be saved there', () => {
    mockApi({});
    const save = vi.fn();
    ui(<WorkflowStateWidget status="in_review" savedStatus="draft" reqType="functional" draft={{}} onTransition={() => {}} onSave={save} />);
    expect(screen.getByText(/Not saved yet \(was Draft\)/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save move' }));
    expect(save).toHaveBeenCalled();
  });
});

describe('Lists follow a save (#440)', () => {
  it('reloads the decisions', async () => {
    mockApi({});
    ui(<DecisionsList />);
    await waitFor(() => expect(asked('/decisions').length).toBeGreaterThan(0));
    const before = asked('/decisions').length;
    act(() => { window.dispatchEvent(new Event('groma:tree-changed')); });
    await waitFor(() => expect(asked('/decisions').length).toBe(before + 1));
  });
});

describe('Query suggestions (#444)', () => {
  const fields = { status: ['approved', 'in_review'], owner: ['Ann Lee'], safety: [] };
  it('offers fields, then values, for the word being typed', () => {
    expect(suggest('sta', fields)).toEqual(['status:']);
    expect(suggest('brake -status:app', fields)).toEqual(['brake -status:approved']);
    expect(suggest('owner:ann', fields)).toEqual(['owner:"Ann Lee"']);
    expect(suggest('', fields)).toEqual([]);
  });
});

describe('Users without logins (#446)', () => {
  it('explains, and asks the server for nothing', () => {
    mockApi({});
    ui(<UsersPanel onClose={() => {}} />);
    expect(screen.getByRole('note')).toHaveTextContent('nobody logs in');
    expect(screen.getByRole('link')).toHaveAttribute('href', expect.stringContaining('USER_GUIDE'));
    expect(asked('/auth')).toEqual([]);
  });
});

describe('Validation findings (#447)', () => {
  it('name the item and say the problem in words', async () => {
    mockApi({ 'GET /validate': { errors: [{ code: 'missing_description', uid: 'u1', id: 'FR-1', title: 'Blink', field: 'content.description', message: 'Description is required' }], warnings: [] } });
    ui(<ValidationPanel onClose={() => {}} />);
    await screen.findByText('Blink');
    expect(screen.queryByText('missing_description')).toBeNull();
    expect(screen.queryByText(/content\.description/)).toBeNull();
  });
});

describe('The trees (#448)', () => {
  const tree = [
    { uid: 'f', id: 'FR-1', title: 'Blink', req_type: 'functional', status: 'draft', children: [] },
    { uid: 'm', id: 'sec', title: 'Security module', _is_module_group: true, children: [{ uid: 'mf', id: 'SEC-1', title: 'TLS', req_type: 'functional', status: 'draft', children: [] }] },
    { uid: 'n', id: '', title: 'Not in any product', _is_module_group: true, _is_unassigned_group: true, children: [{ uid: 's', id: 'US-1', title: 'Loose story', req_type: 'story', status: 'backlog', children: [] }] }];
  it('keep modules out of Work and say what is missing there', async () => {
    mockApi({ 'GET /products/p1/tree': tree });
    const { unmount } = ui(<RequirementsPanel family="work" />);
    expect(await screen.findByText('Not in any product')).toBeInTheDocument();
    expect(screen.queryByText('Security module')).toBeNull();
    unmount();
    mockApi({ 'GET /products/p1/tree': tree.slice(0, 2) });
    ui(<RequirementsPanel family="work" />);
    expect(await screen.findByText('No work items yet.')).toBeInTheDocument();
  });
});

describe('Help (#437)', () => {
  it('is a dialog that Escape closes', () => {
    const close = vi.fn();
    ui(<HelpPanel onClose={close} />);
    const dialog = screen.getByRole('dialog', { name: 'Help' });
    fireEvent(dialog, new Event('cancel', { cancelable: true }));
    expect(close).toHaveBeenCalled();
  });
});
