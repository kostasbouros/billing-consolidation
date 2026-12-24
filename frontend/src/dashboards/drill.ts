import { blanksOf, buildRoute, DEVICE_LISTS, type DeviceList, type List, type Screen } from "../route";
import type { Widget } from "./api";

/** KPIs whose count is the device grid's with the outcome filter added. */
const OUTCOME_KPIS = new Set(["unexplained", "ended_line_still_invoiced", "ax_only"]);
/** KPIs taken on the 3DT invoice side: the grid's list with the same devices. */
const INVOICE_LISTS: Record<string, DeviceList> = { td_devices: "invoiced", matched: "matched" };

function own(widget: Widget): Record<string, string> {
  const filters = (widget.config?.filters ?? {}) as Record<string, unknown>;
  return Object.fromEntries(
    Object.entries(filters).filter((e): e is [string, string] => typeof e[1] === "string" && e[1] !== ""),
  );
}

/** The widget's filters plus `extra`, or null when one would overwrite the other. */
function merge(base: Record<string, string>, extra: Record<string, string>): Record<string, string> | null {
  for (const [k, v] of Object.entries(extra)) if (base[k] !== undefined && base[k] !== v) return null;
  return { ...base, ...extra };
}

/** The device grid filters that show the same devices a widget (or one of its parts, `extra`)
 * counts, or null where no grid filter gives the same count. Some also need deviceList(). */
export function drillFilters(widget: Widget, extra: Record<string, string> = {}): Record<string, string> | null {
  const filters = own(widget);
  const config = widget.config ?? {};
  switch (widget.type) {
    case "kpi_card": {
      const kpi = String(config.kpi);
      if (kpi === "devices" || INVOICE_LISTS[kpi]) return filters;
      return OUTCOME_KPIS.has(kpi) ? merge(filters, { outcome: kpi }) : null;
    }
    case "outcome_bar":
      return merge(filters, extra);
    case "unexplained_matrix":
      return merge(filters, { outcome: "unexplained", ...extra });
    case "top_customers_by_gap":
    case "device_list":
      return merge(filters, extra);
    default:
      return null;
  }
}

/** The grid list a widget (or its part, `extra`) counts within, if any. A vehicle match has rows on
 * both sides (8 on the 3DT side, 7 on the AX side on the fixture run); the bar counts the invoice's. */
function deviceList(widget: Widget, extra: Record<string, string>): DeviceList | undefined {
  if (widget.type === "kpi_card") return INVOICE_LISTS[String(widget.config?.kpi)];
  return widget.type === "outcome_bar" && extra.outcome === "matched_vehicle" ? "invoiced" : undefined;
}

/** The Devices screen with the devices a widget (or one of its parts) counts, or null. */
export function widgetHref(widget: Widget, extra: Record<string, string> = {}, period?: string, run?: number): string | null {
  const filters = drillFilters(widget, extra);
  return filters && drillHref(filters, period, run, deviceList(widget, extra));
}

/** Where each team KPI's list is, when it is not a list of devices. */
const ELSEWHERE: Partial<Record<List, { screen: Screen; rest?: string }>> = {
  customers_gap: { screen: "customers" },
  overdue_lines: { screen: "reconciliation", rest: "/overdue" },
  active_not_billed: { screen: "reconciliation", rest: "/active-units" },
  live_cases: { screen: "cases" },
  overdue_cases: { screen: "cases" },
};
/** The list a KPI card counts, where it is not the KPI's own name. */
const LIST_OF: Record<string, List> = { match_pct: "unmatched", open_cases: "live_cases" };

/** The list with the rows a team KPI counts, or null for the older KPIs (drillFilters). */
export function kpiList(kpi: string): List | null {
  const list = LIST_OF[kpi] ?? (kpi as List);
  return (DEVICE_LISTS as readonly string[]).includes(list) || ELSEWHERE[list] ? list : null;
}

/** The screen that shows `list` for this widget's filters, in the same month and run. */
export function listHref(list: List, widget: Widget, period?: string, run?: number): string {
  const at = ELSEWHERE[list];
  return `#${buildRoute(at ? { ...at, period, run, list } : { screen: "devices", period, run, list, filters: own(widget) })}`;
}

/** What the link behind a measure's number lists, as the server sends it (app/db/measures.py). */
export type Opens = { list: string | null; filters: Record<string, string>; blank: string[]; count: number | null };

/** Its list is on another screen than Devices. */
export const isElsewhere = (opens: Opens): boolean => !!opens.list && !!ELSEWHERE[opens.list as List];

/** The rows a measure counts, or one part of them: `part` is a filter value, or a blank. */
export function opensHref(opens: Opens, part: Record<string, string>, period?: string, run?: number): string {
  const list = (opens.list ?? undefined) as List | undefined;
  const at = list && ELSEWHERE[list];
  if (at) return `#${buildRoute({ ...at, period, run, list })}`;
  const blank = [...opens.blank, ...blanksOf(part)].join(",");
  return drillHref({ ...opens.filters, ...part, blank }, period, run, list as DeviceList | undefined);
}

/** The Devices screen for these filters, in the same month and run. */
export function drillHref(filters: Record<string, string>, period?: string, run?: number, list?: DeviceList): string {
  return `#${buildRoute({ screen: "devices", period, run, list, filters })}`;
}
