/**
 * Groma was called reqtool until 0.7.0, and kept the browser's saved settings (sign-in name, server address,
 * list width and so on) under "reqtool:" keys. Copy each one to its "groma:" key once, so nothing is lost by
 * the upgrade; the old keys are left alone. Remove in a later release (see groma/legacy.py).
 */
export function copyLegacyStorage(store = globalThis.localStorage) {
  try {
    if (!store) return 0;
    let copied = 0;
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i);
      if (!key || !key.startsWith('reqtool:')) continue;
      const next = 'groma:' + key.slice('reqtool:'.length);
      if (store.getItem(next) === null) { store.setItem(next, store.getItem(key)); copied++; }
    }
    return copied;
  } catch { return 0; }   // storage blocked: nothing to copy
}

// Runs on import: main.jsx imports this module first, before anything reads the storage.
copyLegacyStorage();
