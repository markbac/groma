/**
 * TextPrompt.jsx -- The app's own one-line input dialog (#396), in place of the browser's prompt().
 *
 *   const name = await askText('Name for the change set', { placeholder: 'e.g. ECR-12' });
 *   if (!name) return;          // cancelled or left empty
 *
 * <TextPromptHost /> is mounted once in App. Without it (a unit test) askText falls back to window.prompt.
 */

import { useEffect, useRef, useState } from 'react';

let show = null;

// ``secret`` hides what is typed and keeps it exactly (a password is not trimmed).
export function askText(message, { defaultValue = '', placeholder = '', okLabel = 'OK', multiline = false, secret = false } = {}) {
  if (!show) return Promise.resolve(window.prompt(message, defaultValue));
  return new Promise(resolve => show({ message, defaultValue, placeholder, okLabel, multiline, secret, resolve }));
}

export function TextPromptHost() {
  const [req, setReq] = useState(null);
  const [value, setValue] = useState('');
  const input = useRef(null);
  useEffect(() => {
    show = (r) => { setValue(r.defaultValue || ''); setReq(r); };
    return () => { show = null; };
  }, []);
  useEffect(() => { if (req) setTimeout(() => input.current?.focus(), 0); }, [req]);
  if (!req) return null;
  const finish = (answer) => { const r = req; setReq(null); r.resolve(answer); };
  const ok = () => finish(value.trim() ? (req.secret ? value : value.trim()) : null);
  const Input = req.multiline ? 'textarea' : 'input';
  return (
    <div className="modal-overlay" onClick={() => finish(null)}>
      <div className="modal-box" role="dialog" aria-modal="true" aria-label={req.message}
        onClick={e => e.stopPropagation()} style={{ width: 440 }}>
        <div className="modal-body">
          <div className="field-group">
            <label className="field-label" htmlFor="text-prompt-input">{req.message}</label>
            <Input id="text-prompt-input" ref={input} value={value} placeholder={req.placeholder}
              type={req.secret ? 'password' : undefined} autoComplete={req.secret ? 'new-password' : undefined}
              rows={req.multiline ? 3 : undefined}
              onChange={e => setValue(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Escape') finish(null);
                if (e.key === 'Enter' && !(req.multiline && e.shiftKey)) { e.preventDefault(); ok(); }
              }} />
          </div>
        </div>
        <div className="modal-footer">
          <button type="button" className="btn btn-secondary" onClick={() => finish(null)}>Cancel</button>
          <button type="button" className="btn btn-primary" onClick={ok} disabled={!value.trim()}>{req.okLabel}</button>
        </div>
      </div>
    </div>
  );
}
