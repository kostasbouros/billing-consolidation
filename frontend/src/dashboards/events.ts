import { useEffect } from "react";

const CHANGED = "portal:dashboards-changed";

/** Tell every list of dashboards (the sidebar's) to read itself again: one was copied, deleted,
 * reset or created. */
export function dashboardsChanged(): void {
  window.dispatchEvent(new Event(CHANGED));
}

export function useDashboardsChanged(then: () => void): void {
  useEffect(() => {
    window.addEventListener(CHANGED, then);
    return () => window.removeEventListener(CHANGED, then);
  }, [then]);
}
