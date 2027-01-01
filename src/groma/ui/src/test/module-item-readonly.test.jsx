vi.mock('@uiw/react-codemirror', () => ({ default: () => null }));

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { useEffect } from 'react';
import { AppProvider, useApp } from '../AppContext';
import Editor from '../components/Editor.jsx';

const ok = (body) => Promise.resolve({
  ok: true, status: 200, headers: { get: () => 'application/json' },
  json: () => Promise.resolve(body), text: () => Promise.resolve(JSON.stringify(body)),
});

const ITEM = { uid: 'm-1', id: 'MOD-SEC-001', title: 'TLS 1.2+ for all network transport', req_type: 'security',
  status: 'approved', version: '1.0.0', content: { description: 'All network communication shall use TLS 1.2.' },
  approval: { status: 'approved' } };

function Open({ uid }) {
  const { dispatch } = useApp();
  useEffect(() => {
    dispatch({ type: 'SET_PERMISSIONS', payload: { permissions: ['read', 'write', 'delete', 'manage_config'], role: 'admin' } });
    dispatch({ type: 'NAVIGATE', area: 'requirements', uid, artefactType: 'requirement' });
  }, [dispatch, uid]);
  return null;
}

describe('A requirement from a shared module', () => {
  let item;
  beforeEach(() => {
    global.fetch = vi.fn((url) => {
      const path = new URL(url, 'http://localhost').pathname;
      if (path === '/requirements/m-1') return ok(item);
      if (path === '/requirements/m-1/approvals') return ok({ approvals: [], current_hash: null });
      return ok([]);
    });
  });
  afterEach(() => vi.restoreAllMocks());

  it('opens read-only, says which module to change, and offers no approval actions', async () => {
    item = { ...ITEM, _module: 'comms-security' };
    render(<AppProvider><Open uid="m-1" /><Editor /></AppProvider>);
    expect(await screen.findByText(/belongs to the shared module/)).toHaveTextContent('comms-security');
    expect(screen.getByRole('button', { name: /Save & Commit/ })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Approve this version' })).not.toBeInTheDocument();
  });

  it('an ordinary requirement stays editable', async () => {
    item = { ...ITEM, uid: 'm-1', id: 'CL-SC-1', status: 'reviewed', approval: {} };
    render(<AppProvider><Open uid="m-1" /><Editor /></AppProvider>);
    expect(await screen.findByRole('button', { name: 'Approve this version' })).toBeInTheDocument();
    expect(screen.queryByText(/belongs to the shared module/)).not.toBeInTheDocument();
  });
});
