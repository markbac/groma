/**
 * Dialog.jsx -- The kit's dialog and drawer, as native <dialog> elements. The browser keeps focus inside, closes
 * on Escape and dims the page; clicking the dimmed area closes it too.
 */
import { useLayoutEffect, useRef } from 'react';

/** Props for a <dialog> that is open for as long as it is mounted. */
export function useModalDialog(onClose) {
  const ref = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;       // callers pass a new onClose on every render
  const pressedOutside = useRef(false);
  useLayoutEffect(() => {
    const el = ref.current;
    const before = document.activeElement;
    let live = true;
    el.showModal();
    // React's autoFocus runs before the dialog is shown, so it has no effect here: mark the field instead.
    el.querySelector('[data-autofocus]')?.focus();
    const onCancel = (e) => { if (e.target === el) { e.preventDefault(); close.current?.(); } };
    const onClosed = (e) => { if (live && e.target === el && !el.open) close.current?.(); };
    el.addEventListener('cancel', onCancel);
    el.addEventListener('close', onClosed);
    return () => {
      live = false;
      el.removeEventListener('cancel', onCancel);
      el.removeEventListener('close', onClosed);
      if (el.open) el.close();
      if (before && before.isConnected && typeof before.focus === 'function') before.focus();
    };
  }, []);
  const outside = (e) => {
    if (e.target !== ref.current) return false;
    const r = ref.current.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  return {
    ref,
    onMouseDown: (e) => { pressedOutside.current = outside(e); },
    // Both the press and the release: dragging a text selection out of a field must not close the dialog.
    onClick: (e) => { e.stopPropagation(); if (pressedOutside.current && outside(e)) close.current?.(); },
  };
}

export function Dialog({ title, label, onClose, width = 480, className = '', footer, children }) {
  const props = useModalDialog(onClose);
  return (
    <dialog {...props} className={`nt-dialog ${className}`} aria-label={label || title} style={{ '--dialog-w': `${width}px` }}>
      {title && (
        <div className="dialog-head">
          <h2>{title}</h2>
          <button type="button" className="nt-btn nt-btn-ghost" onClick={onClose} aria-label="Close">✕</button>
        </div>
      )}
      <div className="dialog-body">{children}</div>
      {footer && <div className="nt-dialog-actions">{footer}</div>}
    </dialog>
  );
}
