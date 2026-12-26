import { useCallback } from "react";
import { useHash } from "./useHash";

/** The screens the address can name, in sidebar order. */
export const SCREENS = [
  "dashboards", "reconciliation", "customers", "devices", "cases", "trends", "imports", "rules", "admin",
] as const;
export type Screen = (typeof SCREENS)[number];

/** The dashboard catalogue's filter dimensions (slice 1), in the order an address lists them. */
export const DIMENSIONS = [
  "customer", "company", "product", "service", "region", "business_line", "unit_status", "outcome", "category", "distributor",
] as const;

/** What an address may filter by: a typed device ID, the dimensions, the group of an unexplained
 * device, and "mark" (set by hand). The Devices screen applies "device" and "mark" itself, to the
 * rows it has loaded. */
const FILTERS = ["device", ...DIMENSIONS, "unexplained_group", "mark"] as const;

/** The dimensions a device can have no value for. In the address "blank" repeats
 * ("blank=product&blank=region"); in a route's filters it is one text, "product,region". */
export const BLANKS = ["company", "product", "service", "region", "business_line", "category", "distributor"] as const;
export const blanksOf = (filters: Record<string, string>): string[] => filters.blank?.split(",").filter(Boolean) ?? [];

/** A column of the loaded files as a filter or a split, such as "ax.network_provider" or, for a date,
 * "ax.service_start.year" (app/dashboards/fields.py). The server knows which ones there are. */
export const isColumn = (key: string): boolean => /^(ax|unit|invoice)\.[a-z_]+(\.(year|quarter|month))?$/.test(key);
export const isDatePart = (key: string): boolean => isColumn(key) && key.split(".").length === 3;

/** The lists the KPI cards open, each on its own screen. */
export const DEVICE_LISTS = [
  "in_figures", "invoiced", "matched", "unmatched", "new_unexplained", "resolved_unexplained", "stuck_unexplained", "silent_unexplained", "probable_swaps",
] as const;
export type DeviceList = (typeof DEVICE_LISTS)[number];
export const LISTS = [
  ...DEVICE_LISTS, "customers_gap", "overdue_lines", "active_not_billed", "live_cases", "overdue_cases",
] as const;
export type List = (typeof LISTS)[number];

export type Route = {
  screen: Screen | "unknown";
  /** The path after the screen, e.g. "/users" in "/admin/users". */
  rest: string;
  period?: string;
  run?: number;
  /** The list a KPI card opened; it belongs to its screen, so another screen drops it. */
  list?: List;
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
  const list = query.get("list") as List | null;
  if (list && LISTS.includes(list)) route.list = list;
  for (const key of FILTERS) {
    const value = query.get(key);
    if (value) route.filters[key] = value;
  }
  for (const [key, value] of query) if (isColumn(key) && value) route.filters[key] = value;
  // A dimension with a value can't be blank too: the API refuses both.
  const asked = [...new Set(query.getAll("blank"))];
  const blank = [...BLANKS.filter((b) => asked.includes(b)), ...asked.filter(isColumn)].filter((b) => !route.filters[b]);
  if (blank.length) route.filters.blank = blank.join(",");
  return route;
}

/** The hash (without "#") for a route: query keys in a fixed order, empty values left out. An
 * unknown screen becomes the dashboards. */
export function buildRoute(r: Partial<Route> & { screen: Route["screen"] }): string {
  const query = new URLSearchParams();
  if (r.period) query.set("period", r.period);
  if (r.run) query.set("run", String(r.run));
  if (r.list) query.set("list", r.list);
  for (const key of FILTERS) {
    const value = r.filters?.[key];
    if (value) query.set(key, value);
  }
  for (const key of Object.keys(r.filters ?? {}).filter(isColumn).sort()) if (r.filters![key]) query.set(key, r.filters![key]!);
  for (const b of blanksOf(r.filters ?? {})) query.append("blank", b);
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
    const elsewhere = next.screen !== undefined && next.screen !== now.screen;
    const rest = next.rest ?? (elsewhere ? "" : now.rest);
    const hash = buildRoute({ ...now, ...(elsewhere ? { list: undefined } : {}), ...next, rest });
    if (!options?.replace) {
      window.location.hash = hash;
      return;
    }
    window.history.replaceState(window.history.state, "", `#${hash}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }, []);
  return [route, go];
}
