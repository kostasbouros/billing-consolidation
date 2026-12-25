import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";

export type Registry = components["schemas"]["MeasuresOut"];
type Measure = Registry["measures"][number];
export type MeasureConfig = {
  measure: string; break_down_by?: string | null; months?: number | null; years?: number | null; change?: string | null; filters?: Record<string, string>; blank?: string[];
  chart?: string | null; sort?: string; limit?: number; title?: string | null;
};
type Reason = NonNullable<components["schemas"]["WidgetResult"]["reason"]> | "already_split";

/** How many months a widget can show, up to the one on screen (MeasureConfig.months). */
export const MONTHS = [3, 6, 12, 24];
/** How many years, each as its last loaded month (MeasureConfig.years). */
export const YEARS = [2, 3, 5];
/** What growth is measured against (MeasureConfig.change). */
export const CHANGES = ["previous", "year_before"];
const BY_CHANGE = ["change_desc", "change_asc"];
/** The orders of a split's rows; those by growth only where the widget shows it. */
export const sorts = (c: MeasureConfig) => ["value_desc", "value_asc", "label", "label_desc", ...(c.change ? BY_CHANGE : [])];
/** Counted from the agreements files alone, so a month needs no run, and there is no list to open. */
export const FROM_FILES = new Set(["connections", "subscriptions"]);

/** The approved measures, or null while the server does not take widgets made from them. */
export function useRegistry(wanted: boolean): Registry | null {
  const [registry, setRegistry] = useState<Registry | null>(null);
  useEffect(() => {
    if (!wanted) return;
    let live = true;
    api.GET("/api/v1/dashboard-measures").then(({ data }) => live && data?.enabled && setRegistry(data), () => undefined);
    return () => { live = false; };
  }, [wanted]);
  return registry;
}

const used = (c: MeasureConfig) => new Set([...Object.keys(c.filters ?? {}), ...(c.blank ?? [])]);

/** Why a choice is not offered with the rest of the settings, or null. The same rules as the
 * server's (app/dashboards/measures.py, refusal), which decides. */
export function splitRefusal(m: Measure, c: MeasureConfig, d: string): Reason | null {
  if (m.fixed_outcome && d === "outcome") return "outcome_fixed_by_measure";
  if (!m.breakdowns.includes(d)) return "breakdown_not_allowed";
  return used(c).has(d) ? "already_filtered" : null;
}
export function filterRefusal(m: Measure, c: MeasureConfig, d: string): Reason | null {
  if (m.fixed_outcome && d === "outcome") return "outcome_fixed_by_measure";
  if (!m.filters.includes(d)) return "filter_not_allowed";
  return c.break_down_by === d ? "already_split" : null;
}
export const monthsRefusal = (m: Measure): Reason | null => (m.by_month ? null : "months_not_allowed");
export function chartRefusal(m: Measure, c: MeasureConfig, chart: string): Reason | null {
  if (c.months || c.years) return chart === "number" ? "chart_needs_no_months" : chart === "bar" && c.break_down_by ? "months_split_needs_table" : null;
  if (c.change) return chart === "number" ? "chart_needs_no_change" : chart === "bar" && c.break_down_by ? "change_split_needs_table" : null;
  if (chart === "number") return c.break_down_by ? "chart_needs_no_split" : null;
  if (c.break_down_by) return null;
  return m.breakdowns.length ? "chart_needs_split" : "breakdown_not_allowed";
}

/** The settings without empty ones, and without those that `m` can't have. */
export function tidy(m: Measure, c: MeasureConfig): MeasureConfig {
  const allowed = (d: string) => m.filters.includes(d) && !(m.fixed_outcome && d === "outcome");
  const split = c.break_down_by && splitRefusal(m, { measure: m.key }, c.break_down_by) === null ? c.break_down_by : undefined;
  const filters = Object.fromEntries(Object.entries(c.filters ?? {}).filter(([d, v]) => v && allowed(d) && d !== split));
  const blank = (c.blank ?? []).filter((d) => allowed(d) && d !== split);
  const next: MeasureConfig = { measure: m.key };
  if (split) next.break_down_by = split;
  if (Object.keys(filters).length) next.filters = filters;
  if (blank.length) next.blank = blank;
  if (m.by_month) {
    if (c.months) next.months = c.months;
    if (c.years) next.years = c.years;
    if (c.change) next.change = c.change;
  }
  if (c.chart && chartRefusal(m, next, c.chart) === null) next.chart = c.chart;
  if (c.sort && c.sort !== "value_desc" && sorts(next).includes(c.sort)) next.sort = c.sort;
  if (c.limit) next.limit = c.limit;
  if (c.title) next.title = c.title;
  return next;
}
