/** The rest of the 0.9.0 UX review, on screen: #425, #426, #432, #434, #443, #450. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { useEffect } from 'react';
import { AppProvider, useApp } from '../AppContext';
import CommitModal from '../components/CommitModal';
import Header from '../components/Header';
import { ChangeSetsPanel, ModulesPanel } from '../components/Insight';
import { RequirementsPanel } from '../components/Sidebar';
import { IssuesPage } from '../components/Work';

const json = (body, status = 200) => Promise.resolve({
  ok: status < 400, status, statusText: 'x', headers: { get: () => 'application/json' }, json: () => Promise.resolve(body),
});
function mockApi(routes) {
  global.fetch = vi.fn((url, opts = {}) => {
    for (const [key, val] of Object.entries(routes)) {
      const [m, p] = key.split(' ');
      if (m === (opts.method || 'GET') && String(url).startsWith(p)) return json(typeof val === 'function' ? val() : val);
    }
    return json({});
  });
}
const sent = (method, prefix) => global.fetch.mock.calls.filter(([u, o]) => (o?.method || 'GET') === method && u.startsWith(prefix))
  .map(([, o]) => (o?.body ? JSON.parse(o.body) : null));
function Product() {
  const { dispatch } = useApp();
  useEffect(() => { dispatch({ type: 'SET_ACTIVE_PRODUCT', payload: { id: 'p1' } }); }, [dispatch]);
  return null;
}
const ui = (el) => render(<AppProvider><Product />{el}</AppProvider>);
beforeEach(() => localStorage.clear());
afterEach(() => vi.restoreAllMocks());

describe('Version step (#426)', () => {
  it('chooses the step that fits the change and says why, until you choose', async () => {
    mockApi({ 'POST /git/version-step': { step: 'major', reason: 'Statement changed', id: 'FR-1' } });
    const onCommit = vi.fn(async () => {});
    ui(<CommitModal item={{ uid: 'u', req_type: 'functional', content: { description: 'New' } }} defaultMessage="m" onCommit={onCommit} onClose={() => {}} />);
    await waitFor(() => expect(screen.getByRole('radio', { name: /MAJOR/ })).toBeChecked());
    expect(screen.getByText('Suggested: major. Statement changed.')).toBeTruthy();
    expect(sent('POST', '/git/version-step')[0]).toMatchObject({ uids: ['u'], draft: { content: { description: 'New' } } });
    fireEvent.click(screen.getByRole('radio', { name: /MINOR/ }));
    fireEvent.click(screen.getByText('Commit', { selector: 'button' }));
    await waitFor(() => expect(onCommit).toHaveBeenCalledWith('m', 'minor', null));
  });
});

describe('Change sets (#425)', () => {
  it('the header says which one you are in', async () => {
    mockApi({ 'GET /git/status': { changeset: 'ECR-12', items: [], staged: [] } });
    ui(<Header />);
    expect(await screen.findByRole('link', { name: /Change set: ECR-12/ })).toBeTruthy();
  });
  it('a merged one offers Delete in place of Merge', async () => {
    mockApi({ 'GET /changesets': [{ name: 'done', branch: 'changeset/done', base: 'main', current: false, merged: true },
      { name: 'open', branch: 'changeset/open', base: 'main', current: false, merged: false }] });
    ui(<ChangeSetsPanel onClose={() => {}} />);
    const done = within((await screen.findByText('done')).closest('.ins-row'));
    expect(done.getByText('merged')).toBeTruthy();
    expect(done.queryByRole('button', { name: 'Merge' })).toBeNull();
    expect(done.getByRole('button', { name: 'Delete' })).toBeTruthy();
    const open = within(screen.getByText('open').closest('.ins-row'));
    expect(open.getByRole('button', { name: 'Merge' })).toBeTruthy();
    expect(open.queryByRole('button', { name: 'Delete' })).toBeNull();
  });
});

describe('Reporting an issue (#432)', () => {
  it('saves nothing until Submit, which needs a title and what happened', async () => {
    mockApi({ 'GET /work/issues': { issues: [], converted: [] }, 'GET /requirements/i1/review-requests': [],
      'GET /requirements/i1/approvals': { approvals: [], current_hash: null }, 'POST /requirements': { uid: 'i1', id: 'ISS-001' } });
    ui(<IssuesPage />);
    fireEvent.click(await screen.findByText('+ Report issue'));
    const form = within(await screen.findByRole('dialog', { name: 'Report an issue' }));
    fireEvent.change(form.getByLabelText('Title'), { target: { value: 'No sound' } });
    expect(form.getByRole('button', { name: 'Submit' })).toBeDisabled();
    fireEvent.change(form.getByLabelText('What happened'), { target: { value: 'It stays silent.' } });
    fireEvent.change(form.getByLabelText('What you expected'), { target: { value: 'A beep.' } });
    expect(sent('POST', '/requirements')).toHaveLength(0);
    fireEvent.click(form.getByRole('button', { name: 'Submit' }));
    await waitFor(() => expect(sent('POST', '/requirements')).toHaveLength(1));
    expect(sent('POST', '/requirements')[0]).toMatchObject({ title: 'No sound', req_type: 'issue', priority: 'medium',
      content: { description: 'It stays silent.' }, custom_fields: { expected: 'A beep.' } });
  });
});

describe('The tree (#434)', () => {
  const leaf = (uid, id) => ({ uid, id, title: `Title ${id}`, req_type: 'functional', children: [] });
  const TREE = [{ ...leaf('a', 'A'), children: [{ ...leaf('b', 'B'), children: [leaf('c', 'C')] }] }, leaf('d', 'D')];
  const row = (id) => screen.getByText(`Title ${id}`).closest('[role="treeitem"]');

  it('a click selects, only the arrow opens and closes', async () => {
    mockApi({ 'GET /products/p1/tree': TREE });
    ui(<RequirementsPanel />);
    fireEvent.click(await screen.findByText('Title A'));
    expect(row('A')).toHaveAttribute('aria-selected', 'true');
    expect(row('A')).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(row('A').querySelector('.tree-node-toggle'));
    expect(row('A')).toHaveAttribute('aria-expanded', 'false');
  });

  it('follows the tree keys', async () => {
    mockApi({ 'GET /products/p1/tree': TREE });
    ui(<RequirementsPanel />);
    await screen.findByText('Title B');
    const press = (key) => fireEvent.keyDown(document.activeElement, { key });
    row('A').focus();
    press('ArrowDown'); expect(row('B')).toHaveFocus();
    press('ArrowRight'); expect(row('B')).toHaveAttribute('aria-expanded', 'true');
    press('ArrowRight'); expect(row('C')).toHaveFocus();
    press('ArrowLeft'); expect(row('B')).toHaveFocus();
    press('End'); expect(row('D')).toHaveFocus();
    press('ArrowUp'); expect(row('C')).toHaveFocus();
    press('Home'); expect(row('A')).toHaveFocus();
    press('Enter'); expect(row('A')).toHaveAttribute('aria-selected', 'true');
  });

  it('opens what the new item is under', async () => {
    let tree = [{ ...leaf('a', 'A'), children: [leaf('b', 'B')] }];
    mockApi({ 'GET /products/p1/tree': () => tree, 'GET /hierarchy/children/': { allowed_children: ['functional'] },
      'POST /requirements': () => { tree = [{ ...leaf('a', 'A'), children: [{ ...leaf('b', 'B'), children: [leaf('n', 'N')] }] }]; return { uid: 'n', id: 'N' }; } });
    ui(<RequirementsPanel />);
    fireEvent.click(await screen.findByRole('button', { name: 'Add child to B' }));
    expect(await screen.findByText('Title N')).toBeTruthy();
    expect(row('N')).toHaveAttribute('aria-selected', 'true');
  });
});

describe('Modules (#443)', () => {
  it('a new module has a title and an id made from it', async () => {
    mockApi({ 'GET /modules': [], 'POST /modules': {} });
    ui(<ModulesPanel onClose={() => {}} />);
    fireEvent.click(await screen.findByText('+ New module'));
    const form = within(await screen.findByRole('dialog', { name: 'New module' }));
    fireEvent.change(form.getByLabelText('Title'), { target: { value: 'Power & charging' } });
    fireEvent.click(form.getByRole('button', { name: 'Create' }));
    await waitFor(() => expect(sent('POST', '/modules')).toEqual([{ id: 'power-charging', title: 'Power & charging' }]));
  });
  it('offers to fill a local module, not one from a remote', async () => {
    mockApi({ 'GET /modules/m/consumers': [], 'GET /modules/m': { manifest: { id: 'm', title: 'M', version: '1.0.0', git_remote: 'https://example.com/x' }, requirements: [] },
      'GET /modules/l/consumers': [], 'GET /modules/l': { manifest: { id: 'l', title: 'L', version: '1.0.0' }, requirements: [{ uid: 'r', id: 'FR-9', title: 'Nine' }] },
      'GET /modules': [{ id: 'm', title: 'Remote one', version: '1' }, { id: 'l', title: 'Local one', version: '1' }] });
    ui(<ModulesPanel onClose={() => {}} />);
    fireEvent.click(await screen.findByText('Remote one'));
    await screen.findByText('Used by');
    expect(screen.queryByText('Move requirements here')).toBeNull();
    fireEvent.click(screen.getByText('Back to modules'));
    fireEvent.click(await screen.findByText('Local one'));
    expect(await screen.findByText('Move requirements here')).toBeTruthy();
    expect(screen.getByText('Nine')).toBeTruthy();
  });
});
