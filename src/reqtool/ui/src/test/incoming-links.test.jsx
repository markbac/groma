import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { goLink, goRef } from '../route';
import { Development } from '../components/ItemInsight';

describe('short links (/go/CL-FR-1)', () => {
  it('reads the ID from a #/go/ address, decoded', () => {
    expect(goRef('#/go/CL-FR-1')).toBe('CL-FR-1');
    expect(goRef('#go/a%20b')).toBe('a b');
    expect(goRef('#/requirements?item=u1')).toBeNull();
    expect(goRef('')).toBeNull();
  });

  it('builds the link next to where the app is served, also under a sub-path', () => {
    expect(goLink('CL-FR-1', 'http://host:8765/#/requirements?item=u1')).toBe('http://host:8765/go/CL-FR-1');
    expect(goLink('CL-FR-1', 'https://x.example/reqtool/index.html?a=1#/work')).toBe('https://x.example/reqtool/go/CL-FR-1');
    expect(goLink('A B', 'http://h/')).toBe('http://h/go/A%20B');
  });
});

const json = (body) => Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve(body) });

describe('Development: GitHub issues, pull requests and commits that mention an item', () => {
  afterEach(() => vi.restoreAllMocks());

  it('lists pull requests and issues (open first) and commits, as links that open GitHub', async () => {
    global.fetch = vi.fn((url) => {
      if (url.includes('/github-links')) return json([
        { kind: 'issue', repo: 'org/dev', number: 7, title: 'Broker drops messages', state: 'closed', url: 'https://github.com/org/dev/issues/7', updated_at: '2026-12-22' },
        { kind: 'pull_request', repo: 'org/dev', number: 12, title: 'Add retry', state: 'open', url: 'https://github.com/org/dev/pull/12', updated_at: '2026-12-23' },
      ]);
      if (url.includes('/commits')) return json([{ repo: 'org/dev', sha: 'abc12345', message: 'Fix FR-001', url: 'https://github.com/org/dev/commit/abc12345' }]);
      return json({});
    });
    render(<Development uid="u1" />);
    expect(await screen.findByText('Development (3)')).toBeTruthy();
    const links = screen.getAllByRole('link');
    expect(links.map(a => a.getAttribute('href'))).toEqual([
      'https://github.com/org/dev/pull/12', 'https://github.com/org/dev/issues/7', 'https://github.com/org/dev/commit/abc12345']);
    expect(links[0].getAttribute('rel')).toBe('noopener noreferrer');
    expect(screen.getByText('PR · Open')).toBeTruthy();
    expect(screen.getByText('Issue · Closed')).toBeTruthy();
  });

  it('says so when nothing mentions the item', async () => {
    global.fetch = vi.fn(() => json([]));
    render(<Development uid="u1" />);
    expect(await screen.findByText(/No GitHub issue, pull request or commit mentions this item yet/)).toBeTruthy();
  });
});
