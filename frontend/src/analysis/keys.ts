import { useEffect, useRef } from "react";

/** True while focus is somewhere a key types text or picks an option. */
export function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName);
}

/** True for a row of an analysis list (rows carry `data-row`, their position). */
export function isRow(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && target.hasAttribute("data-row");
}

/** j and k move the selected row, Enter opens it; not while typing or with Ctrl, Alt or Meta.
 * Enter opens only from a row or the page itself, so a focused button or link keeps its own Enter. */
export function useRowKeys(
  count: number,
  selected: number,
  setSelected: (i: number) => void,
  onOpen: (i: number) => void,
): void {
  const now = useRef({ count, selected, setSelected, onOpen });
  now.current = { count, selected, setSelected, onOpen };

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.ctrlKey || e.altKey || e.metaKey || typing(e.target)) return;
      const { count: n, selected: at, setSelected: set, onOpen: open } = now.current;
      if (n === 0) return;
      if (e.key === "j") set(Math.min(at + 1, n - 1));
      else if (e.key === "k") set(Math.max(at - 1, 0));
      else if (e.key === "Enter" && (e.target === document.body || isRow(e.target))) open(at);
      else return;
      e.preventDefault();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
}
