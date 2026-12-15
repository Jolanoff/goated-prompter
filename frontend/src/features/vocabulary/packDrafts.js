/** The user's own packs opened in the editor, by pack id: { file, form, past }. past holds the form before each unsaved
 * change, oldest first, so a pack keeps its edits while another one is open and every change can be undone. */
import { packForm } from "./packEditing.js";

const withPack = (state, id, pack) => ({ ...state, [id]: { ...state[id], ...pack } });

export function packDrafts(state, action) {
  const { id } = action, pack = state[id];
  switch (action.type) {
    case "opened": // a pack with unsaved changes keeps them
      return pack?.past.length ? state : withPack(state, id, { file: action.file, form: packForm(action.file), past: [] });
    case "changed": { // edit: form -> form; typing on in one field (the same step) stays one change
      const form = action.edit(pack.form), last = pack.past.at(-1);
      const past = action.step && last?.step === action.step ? pack.past
        : [...pack.past, { step: action.step, form: pack.form }];
      return withPack(state, id, { form, past });
    }
    case "undone":
      return pack.past.length ? withPack(state, id, { form: pack.past.at(-1).form, past: pack.past.slice(0, -1) }) : state;
    case "discarded":
      return pack.past.length ? withPack(state, id, { form: pack.past[0].form, past: [] }) : state;
    case "saved": // form is the one that was sent; anything changed since is still unsaved
      return withPack(state, id, { file: action.file, past: pack.form === action.form ? [] : [{ form: action.form }] });
    case "closed": // every pack without unsaved changes is read again when it is next shown, and so are ids
      return Object.fromEntries(Object.entries(state)
        .filter(([key, { past }]) => past.length && !action.ids?.includes(key)));
    default:
      throw new Error(`Unknown pack action: ${action.type}`);
  }
}

export const isUnsaved = (pack) => !!pack?.past.length;
