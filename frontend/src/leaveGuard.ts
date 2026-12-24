import { useEffect } from "react";

type Guard = { here: string; question: string; stays?: (hash: string) => boolean };
let guard: Guard | null = null;

/** Asks before another screen opens. Refused, the address goes back to what it was and no screen
 * hears of the change. Browsers call a window's listeners in the order they were added, so this one
 * is added as the module loads: `useHash` imports it, and adds its own only once a screen is drawn. */
window.addEventListener("hashchange", (e) => {
  if (!guard || window.location.hash === guard.here) return;
  if (guard.stays?.(window.location.hash)) {
    guard.here = window.location.hash;
    return;
  }
  if (window.confirm(guard.question)) return;
  e.stopImmediatePropagation();
  window.history.replaceState(window.history.state, "", guard.here || window.location.pathname);
});

/** While `dirty`, asks before the page is closed or another screen opens. `stays` tells an address
 * that keeps the changes, such as another month of the same dashboard; keep it the same
 * function between renders. */
export function useLeaveGuard(dirty: boolean, question: string, stays?: (hash: string) => boolean): void {
  useEffect(() => {
    if (!dirty) return;
    const mine: Guard = { here: window.location.hash, question, stays };
    guard = mine;
    const closing = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", closing);
    return () => {
      if (guard === mine) guard = null;
      window.removeEventListener("beforeunload", closing);
    };
  }, [dirty, question, stays]);
}
