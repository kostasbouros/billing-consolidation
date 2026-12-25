/** The ready-made widgets of the gallery, each a measure with its settings and size (ADR 0012). */
type Ready = { config: Record<string, unknown>; w: number; h: number };

export const NUMBER = { w: 3, h: 4 };
export const PARTS = { w: 6, h: 8 };
/** Growth of many months next to each other. */
export const WIDE = { w: 12, h: 11 };

export const READY: Ready[] = [
  { config: { measure: "unexplained" }, ...NUMBER },
  { config: { measure: "unexplained", break_down_by: "product" }, ...PARTS },
  { config: { measure: "unexplained", break_down_by: "customer", chart: "table", limit: 20 }, ...PARTS },
  { config: { measure: "new_unexplained" }, ...NUMBER },
  { config: { measure: "stuck_unexplained", break_down_by: "customer" }, ...PARTS },
  { config: { measure: "match_pct" }, ...NUMBER },
  { config: { measure: "td_devices", break_down_by: "outcome" }, ...PARTS },
  { config: { measure: "ax_only", break_down_by: "business_line" }, ...PARTS },
  { config: { measure: "silent_unexplained", break_down_by: "company", chart: "table" }, ...PARTS },
  { config: { measure: "open_cases" }, ...NUMBER },
  { config: { measure: "unexplained", months: 12 }, ...PARTS },
  { config: { measure: "unexplained", break_down_by: "product", months: 6 }, ...PARTS },
  { config: { measure: "connections", break_down_by: "product", months: 12, years: 2, change: "previous" }, ...WIDE },
];

/** Where "Build your own" starts; roomy enough for a split. */
export const OWN: Ready = { config: { measure: "unexplained" }, w: 4, h: 5 };
