// Fixtures for the dashboard screen tests: a signed-in analyst and a fake API with two dashboards.
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

export const ANALYST = { ...ME_ADMIN, id: 3, permissions: ["dashboards:read", "dashboards:create", "dashboards:share", "runs:read"] };
export const KPI = { id: "k1", type: "kpi_card", version: 1, config: { kpi: "unexplained" }, x: 0, y: 0, w: 2, h: 2 };
export const board = (id: number, extra: Record<string, unknown> = {}) => ({
  id, name: id === 1 ? "Default" : `Board ${id}`, kind: id === 1 ? "default" : "own", owner_id: id === 1 ? null : 3,
  editable: true, layout: { widgets: [KPI] }, schema_version: 1, ...extra,
});

const opt = (e?: string[]) => ({ anyOf: [e ? { enum: e, type: "string" } : { type: "string" }, { type: "null" }], default: null });
const FILTERS = { $defs: { Filters: { type: "object", additionalProperties: false, properties: {
  customer: opt(), company: opt(), product: opt(), service: opt(), region: opt(["greece", "international"]),
  business_line: opt(), unit_status: opt(["Active", "Inactive", "not_in_listing"]),
  outcome: opt(["matched_id", "matched_vehicle", "unexplained", "ax_only"]),
} } } };
const DIMS = ["customer", "company", "product", "service", "region", "business_line", "unit_status", "outcome"];
/** The catalogue in the shape the API sends (pydantic JSON schemas), cut down by hand. */
export const CATALOGUE = [
  { name: "kpi_card", version: 1, dimensions: DIMS, config_schema: { ...FILTERS, type: "object", properties: {
    kpi: { enum: ["devices", "td_devices", "matched", "unexplained", "ax_only"], type: "string" },
    filters: { $ref: "#/$defs/Filters" } } } },
  { name: "outcome_bar", version: 1, dimensions: DIMS, config_schema: { ...FILTERS, type: "object", properties: { filters: { $ref: "#/$defs/Filters" } } } },
  { name: "top_customers_by_gap", version: 1, dimensions: DIMS, config_schema: { ...FILTERS, type: "object", properties: {
    n: { type: "integer", default: 10, minimum: 1, maximum: 50 }, filters: { $ref: "#/$defs/Filters" } } } },
  { name: "trend_12m", version: 1, dimensions: [], config_schema: { type: "object", properties: {} } },
];

export function dashboards(hash: string) {
  window.history.replaceState(null, "", `/#${hash}`);
  return fakeApi({
    "GET /api/v1/dashboards": { status: 200, body: [
      { id: 7, name: "Board 7", kind: "own", owner_id: 3, editable: true },
      { id: 1, name: "Default", kind: "default", owner_id: null, editable: true },
    ] },
    "GET /api/v1/dashboards/1": { status: 200, body: board(1), headers: { ETag: '"d1"' } },
    "GET /api/v1/dashboards/7": { status: 200, body: board(7), headers: { ETag: '"b7"' } },
    "GET /api/v1/dashboard-widgets": { status: 200, body: CATALOGUE },
    "POST /api/v1/runs/12/widget-data": { status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 34, previous: null } }] } },
    "POST /api/v1/runs/13/widget-data": { status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 40, previous: 34 } }] } },
  });
}
