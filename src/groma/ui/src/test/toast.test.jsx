import { describe, it, expect } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { AppProvider, useApp } from '../AppContext';

function Probe() {
  const { toast } = useApp();
  return (
    <div>
      <button onClick={() => toast.success('ok-msg')}>s</button>
      <button onClick={() => toast.error('err-msg')}>e</button>
      <button onClick={() => toast.info('info-msg')}>i</button>
      <button onClick={() => toast('plain-msg', 'warn')}>p</button>
    </div>
  );
}

describe('toast helpers', () => {
  it('supports toast(), toast.success/error/info', () => {
    render(<AppProvider><Probe /></AppProvider>);
    for (const n of ['s', 'e', 'i', 'p']) {
      act(() => screen.getByText(n).click());
    }
    // the kit's own messages, each in its status colour
    for (const [text, kind] of [['ok-msg', 'ok'], ['err-msg', 'bad'], ['info-msg', 'info'], ['plain-msg', 'warn']]) {
      expect(screen.getByText(text).closest('.nt-toast')).toHaveClass(`nt-toast-${kind}`);
    }
  });
});
