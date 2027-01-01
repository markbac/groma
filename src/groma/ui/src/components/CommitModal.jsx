/**
 * CommitModal.jsx -- Save and Commit confirmation dialog.
 * Prompts for message, version step, and optional change ref. ``item`` is the item as edited.
 */

import { useState } from 'react';
import './CommitModal.css';
import { Dialog } from './Dialog';
import { VersionStep, useVersionStep } from './VersionStep';

export default function CommitModal({ onCommit, onClose, changes, item, defaultMessage = '' }) {
  const [message, setMessage] = useState(defaultMessage);
  const version = useVersionStep(item?.uid ? [item.uid] : [],
    item && { req_type: item.req_type, content: item.content, acceptance_criteria: item.acceptance_criteria });
  const [changeRef, setChangeRef] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSubmit = async () => {
    if (!message.trim()) return;
    setBusy(true);
    await onCommit(message.trim(), version.step, changeRef.trim() || null);
    setBusy(false);
  };

  return (
    <Dialog title="Save & Commit" onClose={() => !busy && onClose()} footer={<>
          <button className="nt-btn" onClick={onClose} disabled={busy}>Cancel</button>
          <button className="nt-btn nt-btn-primary" onClick={handleSubmit} disabled={!message.trim() || busy}>
            {busy ? <span className="nt-spinner" /> : 'Commit'}
          </button>
    </>}>
          {changes && <div className="modal-changes">{changes}</div>}
          <div className="field-group">
            <label className="field-label">Commit Message</label>
            <input className="nt-input"
              value={message}
              onChange={e => setMessage(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSubmit()}
              placeholder="Brief description of changes"
              data-autofocus
            />
          </div>

          <VersionStep {...version} />

          <div className="field-group">
            <label className="field-label">Change Reference <span className="field-label-optional">(optional)</span></label>
            <input className="nt-input"
              value={changeRef}
              onChange={e => setChangeRef(e.target.value)}
              placeholder="CR-0042, ECR-123, ..."
            />
          </div>
    </Dialog>
  );
}
