import { useCallback } from "react";
import { useHash } from "./useHash";

/** The screens the address can name, in sidebar order. */
export const SCREENS = [
  "dashboards", "reconciliation", "customers", "devices", "cases", "trends", "imports", "rules", "admin",
] as const;
export type Screen = (typeof SCREENS)[number];

/** The dashboard catalogue's filter dimensions (slice 1), in the order an address lists them. */
export const DIMENSIONS = [
  "customer", "company", "product", "service", "region", "business_line", "unit_status", "outcome",
] as const;

export type Route = {
  screen: Screen | "unknown";
  /** The path after the screen, e.g. "/users" in "/admin/users". */
  rest: string;
  period?: string;
  run?: number;
  filters: Record<string, string>;
};

const PERIOD = /^\d{4}-(0[1-9]|1[0-2])$/;
const RUN = /^[1-9]\d*$/;

/** Reads "/devices?period=2026-11&run=12&outcome=unexplained". Parts that are malformed or
 * unknown are dropped, so a hand-edited or stale link still opens a working page. */
export function parseRoute(hash: string): Route {
  const [path = "", search = ""] = hash.replace(/^#/, "").split("?", 2);
  const [, first = "", ...more] = path.split("/");
  const screen = first === "" ? "dashboards" : (SCREENS as readonly string[]).includes(first)
    ? (first as Screen) : "unknown";
  const query = new URLSearchParams(search);
  const route: Route = { screen, rest: more.length ? `/${more.join("/")}` : "", filters: {} };

  const period = query.get("period");
  if (period && PERIOD.test(period)) route.period = period;
  const run = query.get("run");
  if (run && RUN.test(run)) route.run = Number(run);
  for (const key of DIMENSIONS) {
    const value = query.get(key);
    if (value) route.filters[key] = value;
  }
  return route;
}

/** The hash (without "#") for a route: query keys in a fixed order, empty values left out. An
 * unknown screen becomes the dashboards. */
export function buildRoute(r: Partial<Route> & { screen: Route["screen"] }): string {
  const query = new URLSearchParams();
  if (r.period) query.set("period", r.period);
  if (r.run) query.set("run", String(r.run));
  for (const key of DIMENSIONS) {
    const value = r.filters?.[key];
    if (value) query.set(key, value);
  }
  const search = query.toString();
  const screen = r.screen === "unknown" ? "dashboards" : r.screen;
  return `/${screen}${r.rest ?? ""}${search ? `?${search}` : ""}`;
}

/** The current route, and a setter that keeps the parts it is not given: filters given replace
 * the old ones, and a new screen starts on its own first sub-page. With `replace` the change
 * adds no history entry (for corrections the user did not ask for). */
export function useRoute(): [Route, (next: Partial<Route>, options?: { replace?: boolean }) => void] {
  const route = parseRoute(useHash());
  const go = useCallback((next: Partial<Route>, options?: { replace?: boolean }) => {
    const now = parseRoute(window.location.hash);
    const rest = next.rest ?? (next.screen && next.screen !== now.screen ? "" : now.rest);
    const hash = buildRoute({ ...now, ...next, rest });
    if (!options?.replace) {
      window.location.hash = hash;
      return;
    }
    window.history.replaceState(window.history.state, "", `#${hash}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }, []);
  return [route, go];
}
