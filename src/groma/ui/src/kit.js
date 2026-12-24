/**
 * kit.js -- What the app uses from the Neutralino UI kit's script (window.NT, loaded from index.html).
 */
import { useSyncExternalStore } from 'react';

/** Ask before something that matters. Resolves to true or false: `if (!await confirmAction({...})) return;` */
export const confirmAction = (options) => window.NT.confirm(options);

const KIND = { success: 'ok', error: 'bad', warn: 'warn', info: 'info' };

/** A short message in the corner. The kit keeps it above any open dialog. */
export function showToast(message, kind = 'info', timeout = 3000) {
  window.NT.toast(message, { kind: KIND[kind] || 'info', timeout });
}

// The width at which the kit's own layouts change to their phone form.
const NARROW = '(max-width: 820px)';
const subscribe = (cb) => {
  const mq = window.matchMedia(NARROW);
  mq.addEventListener('change', cb);
  return () => mq.removeEventListener('change', cb);
};

/** True on phones and narrow windows: the menu slides over, and one pane shows at a time. */
export const useNarrow = () => useSyncExternalStore(subscribe, () => window.matchMedia(NARROW).matches);
