import { useEffect, useRef, useState } from 'react';

let loader = null;
let counter = 0;

/** Load Mermaid on first use, so it stays out of the main bundle. */
function loadMermaid() {
  if (!loader) {
    loader = import('mermaid').then(m => {
      return m.default;
    });
  }
  return loader;
}

const isLight = () => document.documentElement.dataset.theme === 'light';

/** Set the colours just before each drawing, so a diagram matches the page's light or dark mode. */
function draw(mermaid, source, light) {
  mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: light ? 'default' : 'dark', flowchart: { htmlLabels: false } });
  return mermaid.render(`wfm-${++counter}`, source);
}

/**
 * Draws Mermaid source (made by the server) as an SVG. If Mermaid cannot load or the source cannot be drawn,
 * the source is shown as text instead.
 */
export function MermaidView({ source, title = 'Workflow diagram' }) {
  const host = useRef(null);
  const [failed, setFailed] = useState(false);
  const [light, setLight] = useState(isLight);

  useEffect(() => {
    const follow = () => setLight(isLight());
    window.addEventListener('nt-theme-change', follow);
    return () => window.removeEventListener('nt-theme-change', follow);
  }, []);

  useEffect(() => {
    let live = true;
    setFailed(false);
    if (!source) return undefined;
    loadMermaid()
      .then(mermaid => draw(mermaid, source, light))
      .then(({ svg }) => { if (live && host.current) host.current.innerHTML = svg; })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [source, light]);

  if (!source) return null;
  if (failed) {
    return (
      <div className="mermaid-view" aria-label={title}>
        <div className="text-muted" style={{ fontSize: 12, marginBottom: 4 }}>The diagram could not be drawn. Mermaid source:</div>
        <pre className="mermaid-source" data-testid="mermaid-source">{source}</pre>
      </div>
    );
  }
  return <div className="mermaid-view" ref={host} role="img" aria-label={title} data-testid="mermaid-diagram" />;
}
