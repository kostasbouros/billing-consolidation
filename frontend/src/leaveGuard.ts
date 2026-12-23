import { useEffect } from "react";

type Guard = { here: string; question: string };
let guard: Guard | null = null;

/** Asks before another screen opens. Refused, the address goes back to what it was and no screen
 * hears of the change. Browsers call a window's listeners in the order they were added, so this one
 * is added as the module loads: `useHash` imports it, and adds its own only once a screen is drawn. */
window.addEventListener("hashchange", (e) => {
  if (!guard || window.location.hash === guard.here || window.confirm(guard.question)) return;
  e.stopImmediatePropagation();
  window.history.replaceState(window.history.state, "", guard.here || window.location.pathname);
});

/** While `dirty`, asks before the page is closed or another screen opens. */
export function useLeaveGuard(dirty: boolean, question: string): void {
  useEffect(() => {
    if (!dirty) return;
    const mine = { here: window.location.hash, question };
    guard = mine;
    const closing = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", closing);
    return () => {
      if (guard === mine) guard = null;
      window.removeEventListener("beforeunload", closing);
    };
  }, [dirty, question]);
}
