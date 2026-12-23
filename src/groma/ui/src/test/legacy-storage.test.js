import { describe, it, expect } from 'vitest';
import { copyLegacyStorage } from '../legacyStorage.js';

function memoryStore(init) {
  const m = new Map(Object.entries(init));
  return { get length() { return m.size; }, key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, String(v)), _m: m };
}

describe('copyLegacyStorage', () => {
  it('copies reqtool: keys to groma: keys, keeps the old ones and never overwrites a newer value', () => {
    const s = memoryStore({ 'reqtool:username': 'ann', 'reqtool:list-width': '320', 'groma:list-width': '400', other: 'x' });
    expect(copyLegacyStorage(s)).toBe(1);
    expect(s.getItem('groma:username')).toBe('ann');
    expect(s.getItem('groma:list-width')).toBe('400');
    expect(s.getItem('reqtool:username')).toBe('ann');
    expect(s.getItem('groma:other')).toBeNull();
  });
  it('does nothing without storage', () => { expect(copyLegacyStorage(null)).toBe(0); });
});
