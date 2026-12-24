/** The phone layout: one pane at a time, page actions in one menu, and the menu holding what the header has no room for. */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { AppProvider, useApp } from '../AppContext';
import Nav from '../components/Nav';
import { usePanes } from '../components/Panes';

const wide = window.matchMedia;
beforeEach(() => {
  window.matchMedia = (query) => ({ matches: true, media: query, addEventListener() {}, removeEventListener() {} });
  global.fetch = vi.fn(() => Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve([]) }));
});
afterEach(() => { window.matchMedia = wide; vi.restoreAllMocks(); });

let ctx;
function Split() {
  ctx = useApp();
  const panes = usePanes('Tree', 'Editor');
  return <><p hidden={panes.hidden(0)}>the list</p><p hidden={panes.hidden(1)}>the detail</p>{panes.switcher}</>;
}
const select = () => act(() => ctx.dispatch({ type: 'SELECT', uid: 'u1', artefactType: 'requirement' }));

describe('narrow windows', () => {
  it('show one pane, and choosing an item brings its detail forward every time', () => {
    render(<AppProvider><Split /></AppProvider>);
    expect(screen.getByText('the list')).toBeVisible();
    expect(screen.getByText('the detail')).not.toBeVisible();
    select();
    expect(screen.getByText('the detail')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Tree' }));
    expect(screen.getByText('the detail')).not.toBeVisible();
    select();   // the same item again
    expect(screen.getByText('the detail')).toBeVisible();
  });

  it('keep Inbox, Help and Account in the menu, which closes on Escape', () => {
    const onClose = vi.fn(), onHelp = vi.fn();
    render(<AppProvider><Nav open onClose={onClose} onHelp={onHelp} /></AppProvider>);
    for (const name of ['Inbox', 'Account']) expect(screen.getByRole('button', { name })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Help' }));
    expect(onHelp).toHaveBeenCalled();
    onClose.mockClear();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
  });
});
