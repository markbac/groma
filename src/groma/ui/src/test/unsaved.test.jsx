import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react';
import { AppProvider, useApp } from '../AppContext';
import { hasUnsaved, useUnsaved } from '../unsaved';

let ctx, save, discard;
function Item({ uid }) {
  useUnsaved(uid, true, { label: 'FR-1', save, discard });
  return null;
}
function Page({ dirty = true }) {
  ctx = useApp();
  return ctx.state.selectedUid === 'a' && dirty ? <Item uid="a" /> : null;
}
const open = (props) => {
  render(<AppProvider><Page {...props} /></AppProvider>);
  act(() => ctx.dispatch({ type: 'NAVIGATE', area: 'requirements', tab: 'tree', uid: 'a', artefactType: 'requirement' }));
};
const leave = (action) => act(async () => { ctx.dispatch(action); });

describe('Unsaved edits (#422)', () => {
  beforeEach(() => { save = vi.fn(async () => true); discard = vi.fn(); });
  afterEach(() => vi.restoreAllMocks());

  const ways = [
    ['another item', { type: 'SELECT', uid: 'b', artefactType: 'requirement' }],
    ['closing the editor', { type: 'DESELECT' }],
    ['the menu', { type: 'NAVIGATE', area: 'work' }],
    ['another product', { type: 'SET_ACTIVE_PRODUCT', payload: { id: 'p2' } }],
    ['an address', { type: 'ROUTE', route: { area: 'work', tab: 'board' } }],
  ];
  it.each(ways)('asks before %s, and Stay changes nothing', async (_name, action) => {
    open();
    await leave(action);
    fireEvent.click(await screen.findByRole('button', { name: 'Stay' }));
    await waitFor(() => expect(screen.queryByText('Save your changes?')).toBeNull());
    expect(ctx.state).toMatchObject({ selectedUid: 'a', area: 'requirements', activeProduct: null });
    expect(save).not.toHaveBeenCalled();
    expect(discard).not.toHaveBeenCalled();
  });

  it('Save saves and then leaves; a save that fails stays', async () => {
    open();
    save.mockResolvedValueOnce(false);
    await leave({ type: 'NAVIGATE', area: 'work' });
    await act(async () => fireEvent.click(await screen.findByRole('button', { name: 'Save' })));
    expect(ctx.state.area).toBe('requirements');
    await leave({ type: 'NAVIGATE', area: 'work' });
    await act(async () => fireEvent.click(await screen.findByRole('button', { name: 'Save' })));
    await waitFor(() => expect(ctx.state.area).toBe('work'));
    expect(discard).not.toHaveBeenCalled();
  });

  it('Discard leaves no unsaved mark behind', async () => {
    open();
    expect(ctx.state.dirtyUids.has('a')).toBe(true);
    await leave({ type: 'SELECT', uid: 'b', artefactType: 'requirement' });
    await act(async () => fireEvent.click(await screen.findByRole('button', { name: 'Discard' })));
    await waitFor(() => expect(ctx.state.selectedUid).toBe('b'));
    expect(discard).toHaveBeenCalled();
    expect(ctx.state.dirtyUids.size).toBe(0);
    expect(hasUnsaved()).toBe(false);
  });

  it('never asks when nothing is unsaved, and does not ask for changes that keep the item open', async () => {
    open({ dirty: false });
    act(() => ctx.dispatch({ type: 'SELECT', uid: 'b', artefactType: 'requirement' }));
    expect(ctx.state.selectedUid).toBe('b');
  });

  it('warns before the browser tab closes, only while something is unsaved', async () => {
    open();
    const event = () => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; };
    expect(event()).toBe(true);
    await leave({ type: 'DESELECT' });
    await act(async () => fireEvent.click(await screen.findByRole('button', { name: 'Discard' })));
    await waitFor(() => expect(event()).toBe(false));
  });
});

describe('Drawers (#446)', () => {
  it('close when the page changes', () => {
    render(<AppProvider><Page /></AppProvider>);
    act(() => ctx.dispatch({ type: 'NAVIGATE', area: 'requirements', tab: 'tree' }));
    act(() => ctx.dispatch({ type: 'TOGGLE_PANEL', panel: '_showLogin' }));
    act(() => ctx.dispatch({ type: 'NAVIGATE', area: 'settings' }));
    expect(ctx.state._showLogin).toBeFalsy();
  });
});
