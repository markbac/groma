import { useState, useEffect } from 'react';
import { labelOf } from '../../labels';
import { api } from '../../api';
import { useApp } from '../../AppContext';
import { Panel } from './Panel';

export function MetricsPanel({ onClose, headlines = true }) {
  const { state } = useApp();
  const product = state.activeProduct?.id;
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.metrics.get(product).then(setData).catch(() => setData(null)).finally(() => setLoading(false));
  }, [product]);

  const pct = (n, total) => total ? Math.round(n / total * 100) : 0;

  const STATUS_COLOURS = {
    approved: 'var(--nt-ok)', in_review: 'var(--nt-warn)',
    reviewed: 'var(--nt-accent)', draft: 'var(--nt-subtle-text)',
    deprecated: 'var(--nt-bad)',
  };

  return (
    <Panel title={headlines ? 'Metrics' : 'Quality gaps and activity'} onClose={onClose} width={540}>
      {loading && <div className="panel-loading"><div className="nt-spinner" /></div>}
      {!loading && !data && <div className="text-muted">Could not load metrics.</div>}
      {data && (<>
        {headlines && <div className="metrics-headlines">
          {[
            { label: 'Requirements', value: data.totals.requirements },
            { label: 'Principles',   value: data.totals.principles },
            { label: 'Pending decisions', value: data.totals.open_tbds, warn: data.totals.open_tbds > 0 },
          ].map(({ label, value, warn }) => (
            <div key={label} className="metrics-headline-card">
              <div className={`metrics-headline-value ${warn ? 'metrics-warn' : ''}`}>{value}</div>
              <div className="metrics-headline-label">{label}</div>
            </div>
          ))}
        </div>}

        {headlines && <>
        <div className="metrics-section-title">Approval funnel</div>
        <div className="metrics-funnel">
          {Object.entries(data.status).sort((a,b) => b[1]-a[1]).map(([s, n]) => (
            <div key={s} className="metrics-bar-row">
              <span className="metrics-bar-label">{labelOf.status(s, null, state.hierarchy)}</span>
              <div className="metrics-bar-track">
                <div className="metrics-bar-fill"
                  style={{ width: pct(n, data.totals.requirements) + '%', background: STATUS_COLOURS[s] || 'var(--nt-border)' }} />
              </div>
              <span className="metrics-bar-count">{n}</span>
            </div>
          ))}
        </div>
        <div className="metrics-approval-rate">
          Approval rate: <strong>{data.approval_funnel.approval_rate_pct}%</strong>
        </div>
        </>}

        <div className="metrics-section-title">Quality gaps</div>
        {Object.entries(data.quality_gaps).map(([key, n]) => (
          <div key={key} className="metrics-bar-row">
            <span className="metrics-bar-label">{labelOf.gateCode(key)}</span>
            <div className="metrics-bar-track">
              <div className="metrics-bar-fill"
                style={{ width: pct(n, data.totals.requirements) + '%', background: n > 0 ? 'var(--nt-warn)' : 'var(--nt-border)' }} />
            </div>
            <span className="metrics-bar-count" style={{ color: n > 0 ? 'var(--nt-warn)' : 'var(--nt-subtle-text)' }}>{n}</span>
          </div>
        ))}

        <div className="metrics-section-title">By priority</div>
        <div className="metrics-domain-grid">
          {['critical', 'high', 'medium', 'low'].filter(p => data.priority?.[p]).map(p => (
            <div key={p} className="metrics-domain-chip"><span>{labelOf.plain(p)}</span><span className="metrics-domain-count">{data.priority[p]}</span></div>))}
        </div>

        <div className="metrics-section-title">Activity</div>
        <div className="metrics-velocity">
          <strong>{data.velocity.changes_last_30d}</strong> requirement changes in the last 30 days
        </div>

        <div className="metrics-section-title">By domain</div>
        <div className="metrics-domain-grid">
          {Object.entries(data.domain).sort((a,b) => b[1]-a[1]).map(([d, n]) => (
            <div key={d} className="metrics-domain-chip">
              <span>{d}</span><span className="metrics-domain-count">{n}</span>
            </div>
          ))}
        </div>
      </>)}
    </Panel>
  );
}
