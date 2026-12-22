import { expect, test } from "vitest";
import type { Widget } from "./api";
import { drillFilters, drillHref } from "./drill";

const w = (type: string, config: Record<string, unknown> = {}): Widget =>
  ({ id: "w", type, version: 1, config, x: 0, y: 0, w: 2, h: 2 });

test("an outcome KPI adds its outcome to the widget's filters", () => {
  expect(drillFilters(w("kpi_card", { kpi: "unexplained", filters: { region: "greece" } })))
    .toEqual({ region: "greece", outcome: "unexplained" });
  expect(drillFilters(w("kpi_card", { kpi: "ax_only" }))).toEqual({ outcome: "ax_only" });
  expect(drillFilters(w("kpi_card", { kpi: "ended_line_still_invoiced" }))).toEqual({ outcome: "ended_line_still_invoiced" });
});

test("the all-devices KPI opens the grid with just its filters", () => {
  expect(drillFilters(w("kpi_card", { kpi: "devices", filters: { customer: "542655552" } }))).toEqual({ customer: "542655552" });
});

test("KPIs the grid can't reproduce are not links", () => {
  // The grid has no invoice-side filter, and active units are not devices of the run.
  for (const kpi of ["td_devices", "matched", "active_not_billed"]) {
    expect(drillFilters(w("kpi_card", { kpi })), kpi).toBeNull();
  }
});

test("a bar segment adds its outcome, except a vehicle match (both sides in the grid: 8 + 7)", () => {
  expect(drillFilters(w("outcome_bar", { filters: { company: "PKEA_BBP" } }), { outcome: "matched_id" }))
    .toEqual({ company: "PKEA_BBP", outcome: "matched_id" });
  expect(drillFilters(w("outcome_bar"), { outcome: "matched_vehicle" })).toBeNull();
});

test("a widget filtered on one outcome doesn't link a different one", () => {
  expect(drillFilters(w("kpi_card", { kpi: "unexplained", filters: { outcome: "ax_only" } }))).toBeNull();
  expect(drillFilters(w("kpi_card", { kpi: "unexplained", filters: { outcome: "unexplained" } }))).toEqual({ outcome: "unexplained" });
  expect(drillFilters(w("outcome_bar", { filters: { outcome: "unexplained" } }), { outcome: "matched_id" })).toBeNull();
});

test("a top-customers row adds the customer; a matrix row adds unexplained and the unit status", () => {
  expect(drillFilters(w("top_customers_by_gap", { n: 10 }), { customer: "542655552" })).toEqual({ customer: "542655552" });
  expect(drillFilters(w("unexplained_matrix"), { unit_status: "not_in_listing" }))
    .toEqual({ outcome: "unexplained", unit_status: "not_in_listing" });
});

test("the device list opens the grid with its filters; the trend and import status don't drill", () => {
  expect(drillFilters(w("device_list", { limit: 20, filters: { service: "Google" } }))).toEqual({ service: "Google" });
  expect(drillFilters(w("trend_12m"))).toBeNull();
  expect(drillFilters(w("import_status"))).toBeNull();
});

test("empty filter values are left out", () => {
  expect(drillFilters(w("kpi_card", { kpi: "devices", filters: { customer: "", region: null } }))).toEqual({});
});

test("the link keeps the month and run", () => {
  expect(drillHref({ outcome: "unexplained", region: "greece" }, "2026-11", 12))
    .toBe("#/devices?period=2026-11&run=12&region=greece&outcome=unexplained");
});
