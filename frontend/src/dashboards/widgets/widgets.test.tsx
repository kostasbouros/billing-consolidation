import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { Widget, WidgetResult } from "../api";
import { WidgetView } from "./WidgetView";

afterEach(cleanup);

const w = (type: string, config: Record<string, unknown> = {}): Widget =>
  ({ id: "w1", type, version: 1, config, x: 0, y: 0, w: 2, h: 2 });
const ok = (data: Record<string, unknown>): WidgetResult => ({ id: "w1", status: "ok", data });
const show = (widget: Widget, result?: WidgetResult) =>
  render(<WidgetView widget={widget} result={result} period="2026-11" run={12} />);

test("a KPI card shows its count the Greek way and its change from the previous run", () => {
  show(w("kpi_card", { kpi: "unexplained" }), ok({ value: 1234, previous: 1237 }));
  expect(screen.getByRole("heading", { name: "Unexplained" })).toBeTruthy();
  expect(screen.getByText("1.234")).toBeTruthy();
  expect(screen.getByText("−3 from the previous month")).toBeTruthy();
});

test("a rise shows a plus; no previous run shows no change line", () => {
  show(w("kpi_card", { kpi: "ax_only" }), ok({ value: 10, previous: 7 }));
  expect(screen.getByText("+3 from the previous month")).toBeTruthy();
  cleanup();
  show(w("kpi_card", { kpi: "ax_only" }), ok({ value: 10, previous: null }));
  expect(screen.queryByText(/previous month/)).toBeNull();
});

test("the matched card shows the match rate and its change in points", () => {
  show(w("kpi_card", { kpi: "matched" }), ok({ value: 105, previous: 100, percent: 62.13, previous_percent: 60.5 }));
  expect(screen.getByText("62,13% of the 3DT devices")).toBeTruthy();
  expect(screen.getByText("+5 from the previous month (+1,63 points)")).toBeTruthy();
});

test("a KPI card links to Devices with the widget's filters, or to the list it counts", () => {
  show(w("kpi_card", { kpi: "unexplained", filters: { region: "greece" } }), ok({ value: 34, previous: null }));
  expect(screen.getByRole("link", { name: /Unexplained/ }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&region=greece&outcome=unexplained");
  cleanup();
  show(w("kpi_card", { kpi: "td_devices" }), ok({ value: 169, previous: null }));
  expect(screen.getByRole("link", { name: "3DT invoiced devices" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&list=invoiced");
});

test("a card's filters are named under its title", () => {
  show(w("kpi_card", { kpi: "devices", filters: { region: "greece", customer: "542655552" } }), ok({ value: 44, previous: null }));
  expect(screen.getByText("Customer 542655552 · Invoice region Greece")).toBeTruthy();
});

test("the outcome bar labels each outcome and links each to its devices", () => {
  show(w("outcome_bar"), ok({ segments: { matched_id: 97, matched_vehicle: 8, unexplained: 34 } }));
  const table = screen.getByRole("table", { name: "Where the 3DT invoice lands" });
  expect(within(table).getByRole("link", { name: "Matched by ID" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&outcome=matched_id");
  expect(within(table).getByRole("link", { name: "Matched by vehicle" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&list=invoiced&outcome=matched_vehicle");
});

test("the trend shows matched and 3DT-only devices by month", () => {
  show(w("trend_12m"), ok({ points: [
    { period: "2026-10", matched: 90, td_only: 12 }, { period: "2026-11", matched: 105, td_only: 34 },
  ] }));
  const table = screen.getByRole("table", { name: "The last 12 months" });
  expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Month", "Matched", "3DT only"]);
});

test("matched on the trend is by ID or vehicle, as on the card; without a vehicle figure it is a gap", () => {
  show(w("trend_12m"), ok({ points: [
    { period: "2026-10", matched: 90, name_matched: null, td_only: 12 },
    { period: "2026-11", matched: 97, name_matched: 8, td_only: 34 },
  ] }));
  const rows = within(screen.getByRole("table", { name: "The last 12 months" })).getAllByRole("row").slice(1);
  expect(rows.map((r) => r.children[1]!.textContent)).toEqual(["–", "105"]);
});

test("top customers list name, devices on each side and the gap, each row a link", () => {
  show(w("top_customers_by_gap", { n: 10 }), ok({ customers: [
    { customer_key: "542655552", name: "Customer A", td_devices: 44, ax_devices: 40, gap: 4 },
    { customer_key: "x9", name: null, td_devices: 0, ax_devices: 3, gap: -3 },
  ] }));
  const rows = screen.getAllByRole("row").slice(1);
  expect([...rows[0]!.children].map((c) => c.textContent)).toEqual(["Customer A", "44", "40", "+4"]);
  expect([...rows[1]!.children].map((c) => c.textContent)).toEqual(["x9", "0", "3", "−3"]);
  expect(screen.getByRole("link", { name: "Customer A" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&customer=542655552");
});

test("the unexplained matrix puts unit status in rows and company in or out of AX in columns", () => {
  show(w("unexplained_matrix"), ok({ rows: [
    { unexplained_group: "company_in_ax", unit_status: "Active", devices: 5 },
    { unexplained_group: "company_not_in_ax", unit_status: "Active", devices: 2 },
    { unexplained_group: "company_not_in_ax", unit_status: "not_in_listing", devices: 27 },
  ] }));
  const rows = screen.getAllByRole("row").map((r) => [...r.children].map((c) => c.textContent));
  expect(rows).toEqual([
    ["Unit status", "Company in AX", "Company not in AX", "Total"],
    ["Active", "5", "2", "7"],
    ["Not in the unit listing", "0", "27", "27"],
  ]);
  expect(screen.getByRole("link", { name: "Not in the unit listing" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&unit_status=not_in_listing&outcome=unexplained");
});

test("each count of the unexplained matrix opens its own devices; a zero does not", () => {
  show(w("unexplained_matrix", { filters: { region: "greece" } }), ok({ rows: [
    { unexplained_group: "company_in_ax", unit_status: "Active", devices: 5 },
  ] }));
  expect(screen.getByRole("link", { name: "Active, Company in AX: 5" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&region=greece&unit_status=Active&outcome=unexplained&unexplained_group=company_in_ax");
  expect(screen.queryByRole("link", { name: /Company not in AX/ })).toBeNull();
});

test("the import status lists the three sources", () => {
  show(w("import_status"), ok({ sources: [
    { source_type: "invoice_3dt", ready: 1, needs_review: 0, warnings: 2 },
    { source_type: "ax", ready: 0, needs_review: 1, warnings: 0 },
    { source_type: "unit_listing", ready: 1, needs_review: 0, warnings: 0 },
  ], finished_at: "2026-12-05T08:00:00Z", published_at: null }));
  const list = screen.getByRole("list", { name: "Sources of the month" });
  expect(within(list).getAllByRole("listitem").map((i) => i.textContent)).toEqual([
    "3DT invoice: Ready (2 warnings)", "AX agreements: Waiting for review", "Unit listing: Ready",
  ]);
  expect(screen.getByText("Not published")).toBeTruthy();
});

test("the device list shows each device's key, outcome and customer", () => {
  show(w("device_list", { limit: 20 }), ok({ devices: [
    { device_key: "ABC123", outcome: "unexplained", customer_key: "542655552", ax_billing_customer_name: null, td_company: "PKEA_BBP" },
  ] }));
  const rows = screen.getAllByRole("row").slice(1);
  expect([...rows[0]!.children].map((c) => c.textContent)).toEqual(["ABC123", "Unexplained", "542655552"]);
  expect(screen.getByRole("link", { name: "All in Devices" }).getAttribute("href")).toBe("#/devices?period=2026-11&run=12");
});

test("a retired widget and an invalid one say so instead of breaking", () => {
  show(w("old_thing"), { id: "w1", status: "retired", data: null });
  expect(screen.getByText("Widget no longer available")).toBeTruthy();
  cleanup();
  show(w("kpi_card", { kpi: "active_not_billed", filters: { region: "greece" } }), { id: "w1", status: "invalid", data: null });
  expect(screen.getByText("This widget's settings are not valid")).toBeTruthy();
});

test("a widget that failed says so and can be tried again", () => {
  const onRetry = vi.fn();
  render(<WidgetView widget={w("outcome_bar")} result={{ id: "w1", status: "error", error: "timeout", data: null }} onRetry={onRetry} />);
  expect(screen.getByText("This widget could not load.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Retry: Where the 3DT invoice lands" }));
  expect(onRetry).toHaveBeenCalledOnce();
});

test("before its data arrives a widget says it is loading", () => {
  show(w("outcome_bar"));
  expect(screen.getByText("Loading…")).toBeTruthy();
});

const cells = (row: HTMLElement) => [...row.children].map((c) => c.textContent);

test("connections by product show each side, the difference and the total", () => {
  show(w("connections_by_product"), ok({
    products: [
      { product: "SAM", td: 1549, ax: 1400, subscriptions: 2197, subscriptions_49: 656, subscriptions_41: 1541 },
      { product: null, td: 10, ax: 0, subscriptions: 0, subscriptions_49: 0, subscriptions_41: 0 },
    ],
    total: { product: null, td: 1559, ax: 1400, subscriptions: 2197, subscriptions_49: 656, subscriptions_41: 1541 },
  }));
  const rows = within(screen.getByRole("table", { name: "Connections and subscriptions by product" })).getAllByRole("row");
  expect(rows.map(cells)).toEqual([
    ["Product", "3DT devices", "AX connections", "AX − 3DT", "Subscriptions", "Sheet 49", "Sheet 41"],
    ["SAM", "1.549", "1.400", "−149", "2.197", "656", "1.541"],
    ["No product", "10", "0", "−10", "0", "0", "0"],
    ["Total", "1.559", "1.400", "−159", "2.197", "656", "1.541"],
  ]);
});

test("connections per month show dashes, not zeros, where there is nothing to compare, and say why", () => {
  const october = { period: "2026-10", opening: null, new: null, disconnected: null, closing: 115, churn: null };
  const november = { period: "2026-11", opening: 115, new: 2, disconnected: 0, closing: 117, churn: 0 };
  const year = { new: 2, disconnected: 0, churn: 0 };
  show(w("connections_b2b"), ok({ months: [october, november], year }));
  const rows = within(screen.getByRole("table", { name: "B2B connections per month" })).getAllByRole("row");
  expect(rows.slice(1).map(cells)).toEqual([
    ["October 2026", "—", "—", "—", "115", "—"],
    ["November 2026", "115", "2", "0", "117", "0,00%"],
    ["Total", "", "2", "0", "", "0,00%"],
  ]);
  expect(screen.getByText(/has no confirmed agreements file/)).toBeTruthy();
  cleanup();
  show(w("connections_b2c"), ok({ months: [november], year }));
  expect(screen.getByText("WITH U CAR and WITH U MOTO.")).toBeTruthy();
  expect(screen.queryByText(/has no confirmed agreements file/)).toBeNull();
});

test("the device list's search opens Devices with that device and the widget's own filters", () => {
  show(w("device_list", { limit: 20, filters: { region: "greece" } }), ok({ devices: [
    { device_key: "ABC123", outcome: "unexplained", customer_key: "C1", ax_billing_customer_name: null },
  ] }));
  const box = screen.getByRole("searchbox", { name: "Device" });
  fireEvent.change(box, { target: { value: " 0017 " } });
  fireEvent.submit(box);
  expect(window.location.hash).toBe("#/devices?period=2026-11&run=12&device=%7E0017&region=greece");
  window.history.replaceState(null, "", "/");
});

test("the device list sorts the devices it shows", () => {
  const d = (device_key: string, outcome: string) => ({ device_key, outcome, customer_key: "C1", ax_billing_customer_name: null });
  show(w("device_list", { limit: 20 }), ok({ devices: [d("B", "unexplained"), d("A", "ax_only")] }));
  const keys = () => screen.getAllByRole("row").slice(1).map((r) => r.children[0]!.textContent);
  expect(keys()).toEqual(["B", "A"]);
  fireEvent.click(screen.getByRole("button", { name: "Device" }));
  expect(keys()).toEqual(["A", "B"]);
  fireEvent.click(screen.getByRole("button", { name: "Device" }));
  expect(keys()).toEqual(["B", "A"]);
});
