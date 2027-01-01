// Creating items, from any button: one path, so the form is always asked first and the item is always
// selected and shown in the tree.
import { api } from './api';
import { askNewItem } from './components/NewItem';
import { labelOf } from './labels';
import { mayLeave } from './unsaved';

const NEW_CONTENT = { description: 'The system shall...', rationale: '', extended_description: '' };

export function templateBody(tmpl, parentId = null) {
  const { content, ...rest } = tmpl.fields || {};
  return {
    title: `New ${tmpl.label}`,
    parentId,
    ...rest,
    content: content || NEW_CONTENT,
  };
}

/** The types of one family (`work` or `requirement`), top-level types first. */
export const familyTypes = (hierarchy, family) =>
  quickTypes(hierarchy).map(q => q.id).filter(t => labelOf.family(t, hierarchy) === family);

/** The types the hierarchy allows under ``reqType``, or null when it says nothing about it. */
export const childTypes = (hierarchy, reqType) => hierarchy?.hierarchy?.[reqType]?.allowed_children || null;

/**
 * Ask for the type, title and parent (see askNewItem), then create the item, select it and refresh the tree.
 * ``fields`` are further fields of the new item, such as a template's. Returns the new item, or null when it was
 * cancelled or failed. A new top-level item joins ``product`` (#387); the server ignores it for an item with a parent.
 */
export async function createNew({ fields = {}, ...ask }, { dispatch, toast, hierarchy, hasProduct = true, product = null }) {
  if (!hasProduct) { toast('Choose a product in the header first, or add one with + Product', 'info'); return null; }
  if (!await mayLeave()) return null;
  const type = ask.type || ask.types?.[0];
  const answer = await askNewItem({ ...ask, typeLabel: ask.typeLabel || (type && labelOf.type(type, hierarchy)) });
  if (!answer) return null;
  const body = { ...(answer.req_type === 'functional' ? { content: NEW_CONTENT } : {}), ...fields, ...answer };
  try {
    const item = await api.requirements.create(product ? { ...body, product } : body);
    dispatch({ type: 'SELECT', uid: item.uid, artefactType: 'requirement' });
    window.dispatchEvent(new Event('groma:tree-changed'));
    return item;
  } catch (err) {
    toast(err.message, 'error');
    return null;
  }
}

/** What createNew needs to start from a template: its type is fixed, its fields go into the new item. */
export const fromTemplate = (tmpl) => {
  const fields = templateBody(tmpl);
  return { heading: `New from "${tmpl.label}"`, type: fields.req_type || 'functional', typeLabel: tmpl.label, fields };
};

// Types to offer for quick create: the repository's own, top-level types first.
export function quickTypes(hierarchy) {
  const types = hierarchy?.types || {};
  const rules = hierarchy?.hierarchy || {};
  const children = new Set(Object.values(rules).flatMap(r => r.allowed_children || []));
  return Object.entries(types)
    .map(([id, t]) => ({ id, label: t.label || id, icon: t.icon || '', desc: t.description || '', top: !children.has(id) }))
    .sort((a, b) => (b.top - a.top) || a.label.localeCompare(b.label));
}
