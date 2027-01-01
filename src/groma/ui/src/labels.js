/**
 * labels.js -- Plain labels for ids shown to people (#375). Statuses, types and link types come from the
 * workflow and type configuration (hierarchy.yaml) where it gives a label; otherwise the id is written in
 * sentence case, so `not_reproducible` reads "Not reproducible" and `in_review` reads "In review".
 */

const WORK_TYPES = new Set(['theme', 'initiative', 'epic', 'feature', 'story', 'task', 'bug', 'spike', 'issue']);

// Link types read differently from each end.
const LINK_LABELS = {
  satisfies: ['Satisfies', 'Satisfied by'],
  implements: ['Implements', 'Implemented by'],
  derived_from: ['Derived from', 'Source of'],
  depends_on: ['Depends on', 'Needed by'],
  depended_by: ['Needed by', 'Depends on'],
  traces_to: ['Traces to', 'Traced from'],
  relates_to: ['Relates to', 'Relates to'],
  conflicts_with: ['Conflicts with', 'Conflicts with'],
  supersedes: ['Supersedes', 'Superseded by'],
};

/** `not_reproducible` -> "Not reproducible". Leaves text that already has capitals or spaces alone. */
export function plain(id) {
  if (id === null || id === undefined) return '';
  const s = String(id);
  if (/[A-Z ]/.test(s)) return s;
  const words = s.replace(/[_-]+/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function workflowFor(reqType, hierarchy) {
  const wfId = hierarchy?.types?.[reqType]?.workflow;
  return wfId ? hierarchy?.workflows?.[wfId] : null;
}

/** The label for a status, from the item type's workflow when it has one. */
export function status(id, reqType, hierarchy) {
  if (!id) return '';
  const wf = workflowFor(reqType, hierarchy);
  const states = wf?.states || [];
  const found = states.find(s => (typeof s === 'string' ? s : s.id) === id);
  if (found && typeof found !== 'string' && found.label) return found.label;
  // Any workflow that knows the state
  for (const w of Object.values(hierarchy?.workflows || {})) {
    const s = (w.states || []).find(x => typeof x !== 'string' && x.id === id && x.label);
    if (s) return s.label;
  }
  return plain(id);
}

/** The label for an item type ("Defect" for `bug`, "Stakeholder need" for `stakeholder_need`). */
export function type(id, hierarchy) {
  const label = hierarchy?.types?.[id]?.label;
  return label || plain(id);
}

/** The label for a link type, from the source's end (``reverse`` for the target's end). */
export function link(id, reverse = false, hierarchy) {
  const configured = (hierarchy?.default_relationship_types || []).find(r => r.id === id);
  if (LINK_LABELS[id]) return LINK_LABELS[id][reverse ? 1 : 0];
  return configured?.label ? plain(configured.label.toLowerCase()) : plain(id);
}

/** `work` or `requirement`, from the type's `family` in hierarchy.yaml, else the built-in default. */
export function family(reqType, hierarchy) {
  const chosen = hierarchy?.types?.[reqType]?.family;
  if (chosen === 'work' || chosen === 'requirement') return chosen;
  return WORK_TYPES.has(reqType) ? 'work' : 'requirement';
}

// Plain words for validation findings (#386). A function gets the finding's field and the item's type labels.
const FINDINGS = {
  missing_required_field: (f, t) => `${fieldName(f, t)} is empty`,
  missing_description: (f, t) => `${t.description_label || 'Description'} is empty`,
  missing_owner: () => 'No owner',
  missing_rationale: () => 'Approved, but there is no rationale',
  missing_test_ref: () => 'Verification is by test but no acceptance criterion links a test',
  approved_no_ac: () => 'Approved, but there are no acceptance criteria',
  missing_compliance_rationale: () => 'The compliance status needs a reason',
  negative_no_counterpart: () => 'A negative requirement needs a positive counterpart link',
  unknown_nfr_key: (f) => `Unregistered NFR key "${String(f || '').replace(/^nfr\./, '')}"`,
  invalid_enum: (f, t) => `${fieldName(f, t)} has a value that is not in its list`,
  broken_uid_ref: () => 'A link points at an item that does not exist',
  duplicate_id: () => 'Another item already uses this ID',
  hash_mismatch: () => 'The file was changed outside Groma (content hash differs)',
  missing_hash: () => 'The item has no content hash (created outside Groma)',
  approval_stale: () => 'The content changed after it was approved',
  approval_signature_invalid: () => 'The approval signature does not match',
  approval_signature_legacy: () => 'The approval has an older signature',
  open_children: () => 'Some child items are still open',
  pending_decision: () => 'A decision this depends on is still pending',
  relationship_violation: () => 'A link breaks the relationship rules',
  parent_cycle: () => 'The parent chain loops back to this item',
  history_near_cap: () => 'The history is nearly at its size limit',
  invalid_custom_field: (f) => `Custom field ${String(f || '').replace(/^custom_fields\./, '')} is not valid`,
};

const FIELD_NAMES = {
  'content.description': null, 'content.rationale': 'Rationale', owner: 'Owner', assignee: 'Assignee',
  acceptance_criteria: 'Acceptance criteria', verification_method: 'Verification method', status: 'Status',
  priority: 'Priority', req_type: 'Type', risk: 'Risk', safety_classification: 'Safety classification',
  'approval.status': 'Approval status', 'verification.status': 'Verification status', title: 'Title',
};

function fieldName(field, typeInfo = {}) {
  if (!field) return 'A required field';
  if (field === 'content.description') return typeInfo.description_label || 'Description';
  if (FIELD_NAMES[field]) return FIELD_NAMES[field];
  return plain(String(field).split('.').pop());
}

/** A plain sentence for a validation finding. ``typeInfo`` is the item type's presentation (its labels). */
export function finding(issue, typeInfo = {}) {
  const make = FINDINGS[issue?.code];
  if (make) return make(issue.field, typeInfo);
  if (issue?.message && !/^[a-z_]+$/.test(issue.message)) return issue.message;
  return plain(issue?.code || 'Problem');
}

// Short names for the findings of the release gate, and for the gaps the traceability and metrics views count (#447).
const SHORT = {
  validation_error: 'Validation error', approval_stale: 'Approval out of date', pending_decision_on_approved: 'Waits on a decision',
  unverified_safety: 'Safety not verified', suspect_link: 'Suspect link', trace_gap: 'No trace', dirty_baseline: 'Not committed',
  not_approved: 'Not approved', not_verified: 'Not verified',
  no_upstream: 'no parent or source', no_downstream: 'nothing derived from it',
  no_ac: 'No acceptance criteria', no_owner: 'No owner', no_rationale: 'No rationale',
};

export const gateCode = (code) => SHORT[code] || plain(code);

/** What a traceability gap means, in words that fit in a sentence. */
export const gap = (code) => (SHORT[code] || plain(code)).toLowerCase();

/** What a progress percentage is made of: points, or items where nothing is estimated (#428). */
export function progress(n) {
  const pct = `${Math.round(Number(n?.progress_pct) || 0)}%`;
  if (n?.total_estimate > 0) return `${pct}: ${n.done_estimate} of ${n.total_estimate} points are done. Cancelled items are left out.`;
  if (n?.total_items > 0) return `${pct}: ${n.done_items} of ${n.total_items} items are done. Nothing is estimated, so items are counted. Cancelled items are left out.`;
  return `${pct} of the work below is done`;
}

/** "Ready, In Progress or Cancelled": where an item in ``from`` can go, in words; empty when nowhere. */
export function movesInWords(wf, from) {
  const names = (wf?.transitions?.[from] || []).map(id => wf.states.find(s => s.id === id)?.label || plain(id));
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} or ${names.at(-1)}` : names[0] || '';
}

export const labelOf = { plain, status, type, link, family, finding, fieldName, gateCode, gap, progress };
