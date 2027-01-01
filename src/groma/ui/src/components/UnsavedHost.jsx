/** UnsavedHost.jsx -- Asks what to do with an edit before the item closes: save it, discard it or stay (#422). */
import { useEffect, useState } from 'react';
import { Dialog } from './Dialog';
import { hasUnsaved, setAsker } from '../unsaved';

export function UnsavedHost() {
  const [req, setReq] = useState(null);
  useEffect(() => {
    setAsker(entry => new Promise(resolve => setReq({ label: entry.label, resolve })));
    const beforeUnload = (e) => { if (hasUnsaved()) { e.preventDefault(); e.returnValue = ''; } };
    window.addEventListener('beforeunload', beforeUnload);
    return () => { setAsker(null); window.removeEventListener('beforeunload', beforeUnload); };
  }, []);
  if (!req) return null;
  const answer = (choice) => { setReq(null); req.resolve(choice); };
  return (
    <Dialog title="Save your changes?" width={440} onClose={() => answer('stay')} footer={<>
          <button type="button" className="nt-btn" onClick={() => answer('stay')}>Stay</button>
          <button type="button" className="nt-btn nt-btn-danger" onClick={() => answer('discard')}>Discard</button>
          <button type="button" className="nt-btn nt-btn-primary" data-autofocus onClick={() => answer('save')}>Save</button>
    </>}>
      <p>{req.label} has changes that are not saved yet.</p>
    </Dialog>
  );
}
