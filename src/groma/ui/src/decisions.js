/**
 * decisions.js -- How decision statuses are shown. A decision that is still needed is Pending (stored as
 * `proposed`); `open` and `in_progress` are statuses of records not yet migrated from the old TBD kind (#371).
 */

export const PENDING_STATUSES = ['proposed', 'open', 'in_progress'];

export const DECISION_TABS = [['proposed', 'Pending'], ['accepted', 'Accepted'], ['rejected', 'Rejected'],
  ['superseded', 'Superseded'], ['', 'All']];

export const isPendingDecision = d => PENDING_STATUSES.includes(d?.status);

export const decisionStatusLabel = s => (PENDING_STATUSES.includes(s) ? 'Pending'
  : s === 'resolved' ? 'Accepted' : s ? s.charAt(0).toUpperCase() + s.slice(1) : '');

// Options and the ATAM analysis are written one per line, in the decision itself (#442).
const lines = (t) => (t || '').split('\n').map(s => s.trim()).filter(Boolean);
const pair = (l) => { const i = l.indexOf(':'); return i < 0 ? [l, ''] : [l.slice(0, i).trim(), l.slice(i + 1).trim()]; };

/** Each field of the analysis as text: ``format`` writes the stored value, ``parse`` reads it back. */
export const OPTION_LINES = {
  format: (options) => (options || []).map(o => `${o.name} | + ${(o.pros || []).join('; ')} | - ${(o.cons || []).join('; ')}`).join('\n'),
  parse: (text, before = []) => lines(text).map(l => {
    const [name, pros = '', cons = ''] = l.split('|').map(s => s.trim());
    const split = (s) => s.replace(/^[+-]\s*/, '').split(';').map(x => x.trim()).filter(Boolean);
    return { ...(before || []).find(o => o.name === name), name, pros: split(pros), cons: split(cons) };
  }),
};
export const ATTRIBUTE_LIST = { format: (v) => (v || []).join(', '), parse: (t) => t.split(',').map(s => s.trim()).filter(Boolean) };
export const SENSITIVITY_LINES = {
  format: (v) => (v || []).map(s => `${s.attribute}: ${s.description}`).join('\n'),
  parse: (t) => lines(t).map(l => { const [attribute, description] = pair(l); return { attribute, description }; }),
};
export const TRADEOFF_LINES = {
  format: (v) => (v || []).map(s => `${(s.attributes || []).join('+')}: ${s.description}`).join('\n'),
  parse: (t) => lines(t).map(l => { const [a, description] = pair(l); return { attributes: a.split('+').map(s => s.trim()).filter(Boolean), description }; }),
};
export const LINE_LIST = { format: (v) => (v || []).join('\n'), parse: lines };
