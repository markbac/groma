vi.mock('@uiw/react-codemirror', () => ({ default: () => null }));

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import App from '../App.jsx';

const reply = (status, body) => Promise.resolve({
  ok: status < 400, status, statusText: status === 401 ? 'Unauthorized' : 'Server Error',
  headers: { get: () => 'application/json' },
  json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)),
});

describe('Starting the app', () => {
  beforeEach(() => {
    global.WebSocket = vi.fn(() => ({ addEventListener: vi.fn(), removeEventListener: vi.fn(), close: vi.fn(), readyState: 1 }));
  });
  afterEach(() => vi.restoreAllMocks());

  it('shows no connection error when the server only asks for a sign-in', async () => {
    global.fetch = vi.fn(() => reply(401, { detail: { error: 'unauthorized', message: 'Authentication required' } }));
    await act(async () => { render(<App />); });
    await act(async () => { await new Promise(r => setTimeout(r, 50)); });
    expect(screen.queryByText(/Could not connect to Groma server/)).not.toBeInTheDocument();
  });

  it('still reports a server that cannot be reached', async () => {
    global.fetch = vi.fn(() => reply(500, { detail: { message: 'Boom' } }));
    await act(async () => { render(<App />); });
    expect(await screen.findByText(/Could not connect to Groma server: Boom/)).toBeInTheDocument();
  });
});
