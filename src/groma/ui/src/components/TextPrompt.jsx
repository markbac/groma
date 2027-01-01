/**
 * TextPrompt.jsx -- The app's own one-line input dialog (#396), in place of the browser's prompt().
 *
 *   const name = await askText('Name for the change set', { placeholder: 'e.g. ECR-12' });
 *   if (!name) return;          // cancelled or left empty
 *
 * ``title`` heads the dialog and ``hint`` explains the field, where the question alone is not enough.
 *
 * <TextPromptHost /> is mounted once in App. Without it (a unit test) askText falls back to window.prompt.
 */

import { useEffect, useState } from 'react';
import { Dialog } from './Dialog';

let show = null;

// ``secret`` hides what is typed and keeps it exactly (a password is not trimmed).
export function askText(message, { defaultValue = '', placeholder = '', okLabel = 'OK', multiline = false, secret = false, title, hint } = {}) {
  if (!show) return Promise.resolve(window.prompt(message, defaultValue));
  return new Promise(resolve => show({ message, defaultValue, placeholder, okLabel, multiline, secret, title, hint, resolve }));
}

export function TextPromptHost() {
  const [req, setReq] = useState(null);
  const [value, setValue] = useState('');
  useEffect(() => {
    show = (r) => { setValue(r.defaultValue || ''); setReq(r); };
    return () => { show = null; };
  }, []);
  if (!req) return null;
  const finish = (answer) => { const r = req; setReq(null); r.resolve(answer); };
  const ok = () => finish(value.trim() ? (req.secret ? value : value.trim()) : null);
  const Input = req.multiline ? 'textarea' : 'input';
  return (
    <Dialog title={req.title} label={req.title || req.message} width={440} onClose={() => finish(null)} footer={<>
          <button type="button" className="nt-btn" onClick={() => finish(null)}>Cancel</button>
          <button type="button" className="nt-btn nt-btn-primary" onClick={ok} disabled={!value.trim()}>{req.okLabel}</button>
    </>}>
          <div className="field-group">
            <label className="field-label" htmlFor="text-prompt-input">{req.message}</label>
            <Input id="text-prompt-input" data-autofocus className={req.multiline ? 'nt-textarea' : 'nt-input'} value={value} placeholder={req.placeholder}
              type={req.secret ? 'password' : undefined} autoComplete={req.secret ? 'new-password' : undefined}
              rows={req.multiline ? 3 : undefined}
              onChange={e => setValue(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' && !(req.multiline && e.shiftKey)) { e.preventDefault(); ok(); }
              }} />
            {req.hint && <span className="text-muted" style={{ fontSize: 12 }}>{req.hint}</span>}
          </div>
    </Dialog>
  );
}
