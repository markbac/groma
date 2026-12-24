/** Shared-repo mode (#346): pages that need a server are left out of the tabs and of Ctrl+K. */
vi.mock('@uiw/react-codemirror', () => ({ default: () => null }));

import { useEffect } from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { AppProvider, useApp } from '../AppContext';
import AreaPage from '../components/Areas';
import { CmdPalette } from '../components/Advanced/CmdPalette';

const json = (body) => Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve(body) });
beforeEach(() => { global.fetch = vi.fn(() => json([])); });
afterEach(() => vi.restoreAllMocks());

function Page({ unavailable }) {
  const { dispatch } = useApp();
  useEffect(() => {
    dispatch({ type: 'SET_PERMISSIONS', payload: { permissions: ['manage_webhooks', 'manage_users'], role: 'admin', unavailable } });
    dispatch({ type: 'NAVIGATE', area: 'settings', tab: 'automation' });
  }, []);
  return <><AreaPage open={() => {}} /><CmdPalette onClose={() => {}} onSelect={() => {}} onNavigate={() => {}} /></>;
}
const show = (unavailable) => {
  render(<AppProvider><Page unavailable={unavailable} /></AppProvider>);
  fireEvent.change(screen.getByLabelText(/Search items/), { target: { value: 'settings' } });
};

describe('webhooks', () => {
  it('are offered when the mode supports them', () => {
    show([]);
    expect(screen.getByRole('tab', { name: 'Webhooks', hidden: true })).toBeInTheDocument();
    expect(screen.getByText('Settings: webhooks')).toBeInTheDocument();
  });
  it('are left out in shared-repo mode, and other settings stay', () => {
    show(['presence', 'locks', 'webhooks']);
    expect(screen.queryByRole('tab', { name: 'Webhooks', hidden: true })).not.toBeInTheDocument();
    expect(screen.queryByText('Settings: webhooks')).not.toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Automation', hidden: true })).toBeInTheDocument();
  });
});
