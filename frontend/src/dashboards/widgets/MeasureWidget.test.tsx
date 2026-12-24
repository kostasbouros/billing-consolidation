import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { initI18n } from "../../i18n";
import type { Widget, WidgetResult } from "../api";
import { WidgetView } from "./WidgetView";

afterEach(() => {
  cleanup();
  initI18n("en");
});

const w = (config: Record<string, unknown>): Widget => ({ id: "m1", type: "measure", version: 1, config, x: 0, y: 0, w: 6, h: 7 });
/** What the server answers, cut down by hand from tests/api/test_measure_widget_api.py. */
const data = (extra: Record<string, unknown> = {}) => ({
  value: 34, previous: 37, previous_reason: null, better: "lower", chart: "number", rows: [], rows_not_shown: 0,
  parts_add_up: true, opens: { list: null, filters: { outcome: "unexplained" }, blank: [], count: 34 }, as_of: "run", ...extra,
});
const ok = (extra?: Record<string, unknown>): WidgetResult => ({ id: "m1", status: "ok", data: data(extra) });
const show = (config: Record<string, unknown>, result: WidgetResult, more: Record<string, unknown> = {}) =>
  render(<WidgetView widget={w(config)} result={result} period="2026-11" run={12} permissions={["cases:read"]} {...more} />);

const ROWS = [
  { key: "FMC130", label: "FMC130", kind: "value", count: 20 },
  { key: "FMB920", label: "FMB920", kind: "value", count: 9 },
  { key: null, label: null, kind: "blank", count: 3 },
  { key: null, label: null, kind: "other", count: 2 },
];
const SPLIT = { measure: "unexplained", break_down_by: "product" };

test("a number shows its change, what it counts, and the link to exactly its devices", () => {
  show({ measure: "unexplained" }, ok());
  expect(screen.getByRole("heading", { name: "Unexplained" })).toBeTruthy();
  expect(screen.getByText("34")).toBeTruthy();
  expect(screen.getByText(/−3 from the previous month/).textContent).toContain("better");
  expect(screen.getByText("How is this counted?")).toBeTruthy();
  expect(screen.getByRole("link", { name: "View these 34 devices" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&outcome=unexplained");
});

test("with no earlier month the change is a dash and the reason; a zero is a zero", () => {
  show({ measure: "unexplained" }, ok({ value: 0, previous: null, previous_reason: "no_earlier_month",
    opens: { list: null, filters: { outcome: "unexplained" }, blank: [], count: 0 } }));
  expect(screen.getByText("0")).toBeTruthy();
  expect(screen.getByText("— · No earlier published month")).toBeTruthy();
  expect(screen.queryByRole("link")).toBeNull();
});

test("match % links to the devices that are not matched", () => {
  show({ measure: "match_pct" }, ok({ value: 62.13, previous: null, previous_reason: "no_earlier_month", better: "higher",
    opens: { list: "unmatched", filters: {}, blank: [], count: 64 } }));
  expect(screen.getByText("62,13%")).toBeTruthy();
  expect(screen.getByRole("link", { name: "View these 64 devices" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&list=unmatched");
});

test("open cases open their own screen, only for someone who may read cases", () => {
  const cases = ok({ value: 5, previous: null, previous_reason: "as_of_today", as_of: "today",
    opens: { list: "live_cases", filters: {}, blank: [], count: 5 } });
  show({ measure: "open_cases" }, cases);
  expect(screen.getByRole("link", { name: "View the list" }).getAttribute("href")).toBe("#/cases?period=2026-11&run=12&list=live_cases");
  expect(screen.getByText("As of today")).toBeTruthy();
  cleanup();
  show({ measure: "open_cases" }, cases, { permissions: [] });
  expect(screen.queryByRole("link")).toBeNull();
});

test.each(["bar", "table"])("as a %s, each part has its count and its own link; Other has none", (chart) => {
  show(SPLIT, ok({ chart, rows: ROWS, rows_not_shown: 2, opens: { list: null, filters: { outcome: "unexplained", region: "greece" }, blank: [], count: 34 } }));
  const table = screen.getByRole("table", { name: "Unexplained by product" });
  expect(within(table).getAllByRole("row").slice(1).map((r) => [
    within(r).getByRole("rowheader").textContent, within(r).getAllByRole("cell")[0]!.textContent,
  ])).toEqual([["FMC130", "20"], ["FMB920", "9"], ["(blank)", "3"], ["Other", "2"]]);
  expect(within(table).getByRole("link", { name: "FMC130" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&product=FMC130&region=greece&outcome=unexplained");
  expect(within(table).getByRole("link", { name: "(blank)" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&region=greece&outcome=unexplained&blank=product");
  expect(within(table).queryByRole("link", { name: "Other" })).toBeNull();
});

test("a shortened list offers more rows, up to the limit", () => {
  const more = vi.fn();
  show(SPLIT, ok({ chart: "bar", rows: ROWS, rows_not_shown: 2 }), { onMore: more });
  fireEvent.click(screen.getByRole("button", { name: "Show up to 50 rows" }));
  expect(more).toHaveBeenCalledOnce();
  cleanup();
  show({ ...SPLIT, limit: 50 }, ok({ chart: "bar", rows: ROWS, rows_not_shown: 2 }), { onMore: more });
  expect(screen.queryByRole("button", { name: "Show up to 50 rows" })).toBeNull();
});

test("where a device can have several values, it says so and what is not shown", () => {
  show({ measure: "td_devices", break_down_by: "service" }, ok({ chart: "bar", rows: ROWS.slice(0, 2), rows_not_shown: 3, parts_add_up: false }));
  expect(screen.getByText(/3 more values are not shown/).textContent).toContain("A device can have several values");
});

test("nothing that matches says so, not an empty table", () => {
  show(SPLIT, ok({ value: 0, chart: "bar", rows: [], opens: { list: null, filters: {}, blank: [], count: 0 } }));
  expect(screen.getByText("No devices match")).toBeTruthy();
  expect(screen.queryByRole("table")).toBeNull();
});

test("fixed values are in words, and a title someone wrote is shown as text", () => {
  show({ measure: "td_devices", break_down_by: "region", title: "<b>Mine</b>" },
    ok({ chart: "table", rows: [{ key: "greece", label: "greece", kind: "value", count: 34 }] }));
  expect(screen.getByRole("heading", { name: "<b>Mine</b>" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Greece" })).toBeTruthy();
});

test("a combination the server refuses says why", () => {
  show({ measure: "open_cases", break_down_by: "product" }, { id: "m1", status: "invalid", data: null, reason: "breakdown_not_allowed" });
  expect(screen.getByText("Open cases cannot be split")).toBeTruthy();
});

test("while a new answer is on its way the old one stays, marked as busy", () => {
  show(SPLIT, ok({ chart: "bar", rows: ROWS }), { refreshing: true });
  expect(screen.getByRole("table").closest("[aria-busy=true]")).toBeTruthy();
  expect(screen.getByText("Updating…")).toBeTruthy();
});

test("in Greek the title and the words are Greek", () => {
  initI18n("el");
  show({ measure: "unexplained", break_down_by: "customer", blank: ["product"] }, ok({ chart: "bar", rows: ROWS }));
  expect(screen.getByRole("heading", { name: "Ανεξήγητες ανά πελάτη" })).toBeTruthy();
  expect(screen.getByText("Προϊόν (κενό)")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Δείτε αυτές τις 34 συσκευές" })).toBeTruthy();
});

const MONTHS = [
  { period: "2026-09", run_id: 9, value: 22, count: 22 },
  { period: "2026-10", run_id: null, value: null, count: null },
  { period: "2026-11", run_id: 12, value: 34, count: 34 },
];
const cells = (table: HTMLElement) => within(table).getAllByRole("row").slice(1).map((r) =>
  [within(r).getByRole("rowheader").textContent, ...within(r).getAllByRole("cell").map((c) => c.textContent)]);

test.each(["bar", "table"])("by month as a %s, each month opens its own run; one without a run is a dash", (chart) => {
  show({ measure: "unexplained", months: 3 }, ok({ chart, months: MONTHS, table: [] }));
  const table = screen.getByRole("table", { name: "Unexplained · Last 3 months" });
  expect(cells(table)).toEqual([["September 2026", "22"], ["October 2026", "—"], ["November 2026", "34"]]);
  expect(within(table).getByRole("link", { name: "September 2026" }).getAttribute("href"))
    .toBe("#/devices?period=2026-09&run=9&outcome=unexplained");
  expect(within(table).queryByRole("link", { name: "October 2026" })).toBeNull();
  expect(screen.getByText(/Files not yet run and published are not included/).textContent).toContain("— means no published run");
});

test("match % by month is in percent and opens the devices not matched", () => {
  show({ measure: "match_pct", months: 3 }, ok({ chart: "bar", table: [], opens: { list: "unmatched", filters: {}, blank: [], count: 64 },
    months: [{ period: "2026-09", run_id: 9, value: 70, count: 45 }, { period: "2026-11", run_id: 12, value: 62.13, count: 64 }] }));
  expect(cells(screen.getByRole("table"))).toEqual([["September 2026", "70,00%"], ["November 2026", "62,13%"]]);
  expect(screen.getByRole("link", { name: "September 2026" }).getAttribute("href")).toBe("#/devices?period=2026-09&run=9&list=unmatched");
});

test("months with a split: values down, months across, a total, and each figure opens its devices", () => {
  show({ ...SPLIT, months: 3 }, ok({ chart: "table", months: MONTHS, rows_not_shown: 2, table: [
    { key: "FMC130", label: "FMC130", kind: "value", counts: [0, null, 20] },
    { key: null, label: null, kind: "blank", counts: [3, null, 3] },
    { key: null, label: null, kind: "other", counts: [19, null, 11] },
  ] }));
  const table = screen.getByRole("table", { name: "Unexplained by product · Last 3 months" });
  expect(cells(table)).toEqual([
    ["FMC130", "0", "—", "20"], ["(blank)", "3", "—", "3"], ["Other", "19", "—", "11"], ["Total", "22", "—", "34"],
  ]);
  expect(within(table).getByRole("columnheader", { name: "September 2026" })).toBeTruthy();
  expect(within(table).getByRole("link", { name: "FMC130, November 2026: 20" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&product=FMC130&outcome=unexplained");
  expect(within(table).getByRole("link", { name: "(blank), September 2026: 3" }).getAttribute("href"))
    .toBe("#/devices?period=2026-09&run=9&outcome=unexplained&blank=product");
  expect(within(table).getByRole("link", { name: "Total, September 2026: 22" })).toBeTruthy();
  expect(within(table).getAllByRole("link")).toHaveLength(5); // no zero, no dash, no Other
  expect(screen.getByText(/2 more values are not shown/)).toBeTruthy();
});
