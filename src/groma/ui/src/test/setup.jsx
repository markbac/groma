import '@testing-library/jest-dom';
import { readFileSync } from 'node:fs';
import path from 'node:path';

// Mock @uiw/react-codemirror -- it pulls in a separate React copy in jsdom
// which breaks useContext. In tests we just need a plain textarea.
vi.mock('@uiw/react-codemirror', () => ({
  default: ({ value, onChange, ...props }) => (
    <textarea
      data-testid="codemirror-mock"
      value={value || ''}
      onChange={e => onChange && onChange(e.target.value)}
    />
  ),
}));

// The Neutralino UI kit's script, which index.html loads before the app: dialogs, confirms and messages in the tests
// are the real ones. jsdom has no matchMedia and does not open <dialog>, so those two are filled in first.
window.matchMedia ??= (query) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} });
HTMLDialogElement.prototype.showModal ??= function showModal() { this.open = true; };
HTMLDialogElement.prototype.close ??= function close(value) {
  if (!this.open) return;
  if (value !== undefined) this.returnValue = value;
  this.open = false;
  this.dispatchEvent(new Event('close'));
};
document.addEventListener('submit', (e) => {
  if (e.target.getAttribute('method') !== 'dialog') return;
  e.preventDefault();
  e.target.closest('dialog').close(e.submitter?.value);
});
if (!window.NT) window.eval(readFileSync(path.resolve('public/nt/nt.js'), 'utf8'));
afterEach(() => document.querySelectorAll('.nt-toast, body > dialog').forEach(el => el.remove()));
