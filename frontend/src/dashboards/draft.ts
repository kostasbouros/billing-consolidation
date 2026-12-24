import { useCallback, useState } from "react";
import type { Widget } from "./api";

const STEPS = 50;
type Draft = { past: Widget[][]; now: Widget[] | null; future: Widget[][]; tag?: string };
const NONE: Draft = { past: [], now: null, future: [] };

/** The layout being edited (null: not editing), with undo and redo of the last 50 changes.
 * Changes one after the other with the same `tag`, such as typing in one box, are one step. */
export function useDraft() {
  const [draft, setDraft] = useState<Draft>(NONE);
  const start = useCallback((widgets: Widget[]) => setDraft({ ...NONE, now: widgets }), []);
  const stop = useCallback(() => setDraft(NONE), []);
  const change = useCallback((f: (widgets: Widget[]) => Widget[], tag?: string) => setDraft((d) => {
    if (!d.now) return d;
    const now = f(d.now);
    if (JSON.stringify(now) === JSON.stringify(d.now)) return d;
    const past = tag && tag === d.tag ? d.past : [...d.past, d.now].slice(-STEPS);
    return { past, now, future: [], tag };
  }), []);
  const undo = useCallback(() => setDraft((d) => {
    const before = d.past.at(-1);
    return before && d.now ? { past: d.past.slice(0, -1), now: before, future: [d.now, ...d.future] } : d;
  }), []);
  const redo = useCallback(() => setDraft((d) => {
    const [next, ...future] = d.future;
    return next && d.now ? { past: [...d.past, d.now], now: next, future } : d;
  }), []);
  return { widgets: draft.now, canUndo: draft.past.length > 0, canRedo: draft.future.length > 0, start, stop, change, undo, redo };
}
