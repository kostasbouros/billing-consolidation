import { buildRoute } from "../route";
import type { Widget } from "./api";

/** KPIs whose count is the device grid's with the outcome filter added. */
const OUTCOME_KPIS = new Set(["unexplained", "ended_line_still_invoiced", "ax_only"]);
/** Bar segments the grid doesn't reproduce: a vehicle match lists both its sides in the grid
 * (8 on the 3DT side, 7 on the AX side on the fixture run), the bar only the invoice side.
 * Pinned by backend/tests/api/test_widget_data_api.py::test_outcome_bar_segments_equal_the_grid_by_outcome. */
const NOT_DRILLABLE_SEGMENTS = new Set(["matched_vehicle"]);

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
 * counts, or null where no grid filter gives the same count. */
export function drillFilters(widget: Widget, extra: Record<string, string> = {}): Record<string, string> | null {
  const filters = own(widget);
  const config = widget.config ?? {};
  switch (widget.type) {
    case "kpi_card": {
      const kpi = String(config.kpi);
      if (kpi === "devices") return filters;
      return OUTCOME_KPIS.has(kpi) ? merge(filters, { outcome: kpi }) : null;
    }
    case "outcome_bar":
      return extra.outcome && NOT_DRILLABLE_SEGMENTS.has(extra.outcome) ? null : merge(filters, extra);
    case "unexplained_matrix":
      return merge(filters, { outcome: "unexplained", ...extra });
    case "top_customers_by_gap":
    case "device_list":
      return merge(filters, extra);
    default:
      return null;
  }
}

/** The Devices screen for these filters, in the same month and run. */
export function drillHref(filters: Record<string, string>, period?: string, run?: number): string {
  return `#${buildRoute({ screen: "devices", period, run, filters })}`;
}
