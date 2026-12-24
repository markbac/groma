import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { AppProvider } from '../AppContext';
import { UpdatesPanel } from '../components/Advanced/UpdatesPanel.jsx';

const ok = (body, status = 200) => Promise.resolve({
  ok: status < 400, status, headers: { get: () => 'application/json' },
  json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)),
});

const STATUS = { enabled: true, version: '1.2.0', state: 'idle', behind: 3, helper_running: true,
  current: { commit: 'abc1234', subject: 'old' }, latest: { commit: 'def5678', subject: 'new' },
  checked_at: '2026-12-23T10:00:00+00:00' };

describe('Settings > Updates', () => {
  let status;
  beforeEach(() => {
    global.fetch = vi.fn((url, opts = {}) => {
      if (new URL(url, 'http://localhost').pathname !== '/server/update') return ok([]);
      if (opts.method === 'POST') { status = { ...status, state: 'requested' }; return ok(status, 202); }
      return ok(status);
    });
  });
  afterEach(() => vi.restoreAllMocks());

  it('says how to set it up when the server has no update folder', async () => {
    status = { enabled: false, version: '1.2.0' };
    render(<AppProvider><UpdatesPanel onClose={() => {}} /></AppProvider>);
    expect(await screen.findByText(/not set up on this server/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Update now' })).not.toBeInTheDocument();
  });

  it('shows how far behind it is and asks the helper to update', async () => {
    status = STATUS;
    render(<AppProvider><UpdatesPanel onClose={() => {}} /></AppProvider>);
    expect(await screen.findByText('3 changes')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Update now' }));
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Update Groma now?' })).getByRole('button', { name: 'Update' }));
    await waitFor(() => expect(screen.getByText(/Waiting for the update helper/)).toBeInTheDocument());
    const post = global.fetch.mock.calls.find(([, o]) => o?.method === 'POST');
    expect(JSON.parse(post[1].body)).toEqual({ action: 'update' });
    expect(screen.getByRole('button', { name: 'Update now' })).toBeDisabled();
  });

  it('cannot update when already up to date', async () => {
    status = { ...STATUS, behind: 0 };
    render(<AppProvider><UpdatesPanel onClose={() => {}} /></AppProvider>);
    expect(await screen.findByText('Up to date')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Update now' })).toBeDisabled();
  });
});
