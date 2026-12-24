/**
 * Panel.jsx -- The one container for a screen (#374).
 *
 * Inside a page (an area of the left-hand menu) it renders in place, filling the page. Anywhere else it is the
 * kit's drawer: 480 px, or 720 px for wide content, a header with the title and close, a scrolling body and an
 * optional sticky footer for actions. Escape and the backdrop close it; focus is kept inside and given back.
 */

import { createContext, useContext } from 'react';
import { useModalDialog } from '../Dialog';

export const PageContext = createContext(false);

/** Render the children as pages: every Panel inside fills the page instead of opening a drawer. */
export function InPage({ children }) {
  return <PageContext.Provider value={true}>{children}</PageContext.Provider>;
}

export function Panel({ title, onClose, width, wide, footer, raw, actions, children }) {
  const inPage = useContext(PageContext);
  if (inPage) {
    return (
      <section className={`page-panel ${raw ? 'page-panel--raw' : ''}`} aria-label={typeof title === 'string' ? title : undefined}>
        {actions && <div className="page-panel-actions">{actions}</div>}
        {raw ? children : <div className="page-panel-body">{children}</div>}
        {footer && <div className="page-panel-footer">{footer}</div>}
      </section>
    );
  }
  return <Drawer title={title} onClose={onClose} wide={wide || (width && width > 560)} footer={footer} raw={raw}
    actions={actions}>{children}</Drawer>;
}

export function Drawer({ title, onClose, wide, footer, raw, actions, children }) {
  const props = useModalDialog(onClose);
  return (
    <dialog {...props} className={`nt-dialog nt-drawer side-panel ${wide ? 'side-panel--wide' : ''}`}
      aria-label={typeof title === 'string' ? title : undefined}>
      <div className="side-panel-header">
        <h2 className="side-panel-title">{title}</h2>
        <div className="side-panel-header-actions">
          {actions}
          <button className="nt-btn nt-btn-ghost" onClick={onClose} aria-label="Close">✕</button>
        </div>
      </div>
      {raw ? children : <div className="panel-body">{children}</div>}
      {footer && <div className="side-panel-footer">{footer}</div>}
    </dialog>
  );
}
