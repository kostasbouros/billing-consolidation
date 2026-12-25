import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { TrendsScreen } from "./TrendsScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const point = (period: string, run_id: number | null, more: object) => ({
  period, run_id, history_loaded: run_id === null, td_units: null, ax_units: null, matched: null, td_only: null, ax_only: null,
  routes: null, templates: null, standby: null, once: null, name_matched: null, ended_line_still_invoiced: null,
  probable_swaps: null, td_only_name_match: null, ax_only_name_match: null, td_only_silent_90d: null,
  ax_vehicles_without_serial: null, customers_ok: null, customers_gap: null, customers_routes: null, match_pct: null, ...more,
});
// September came from the old history file: no run, and no match % (a gap in the line).
const POINTS = [
  point("2026-09", null, { td_only: 40, ax_only: 30 }),
  point("2026-10", 8, { match_pct: 61.5, td_only: 35, ax_only: 25, matched: 100 }),
  point("2026-11", 12, { match_pct: 64.25, td_only: 30, ax_only: 20, matched: 110 }),
];
// Device moves come from the compare endpoint; the customer lists from each run's customer rows.
const COMPARE = {
  devices: [{ from_outcome: "unexplained", to_outcome: "matched_id", devices: 4 }],
  customers: [],
};
const customer = (key: string, fromAx: boolean, outcomes: Record<string, number>) => ({
  customer_key: key, customer_from_ax: fromAx, td_devices: 0, ax_devices: 0, outcomes,
  gap: (outcomes.unexplained ?? 0) - (outcomes.ax_only ?? 0), flag: "ok",
});
// Hand-written, by unexplained devices (not by gap, which is unexplained minus AX only):
// new unexplained: C2 (0 → 3), C5 (not in October → 1), C7 (0 → 1, though its gap is -1);
// resolved: C3 (2 → 0); neither: C4 (1 → 2), C6 (3 → 3, though its gap falls from 2 to 0).
const OCTOBER = [
  customer("C2", false, { matched_id: 5 }), customer("C3", true, { unexplained: 2 }),
  customer("C4", false, { unexplained: 1 }), customer("C6", false, { unexplained: 3, ax_only: 1 }),
  customer("C7", false, { matched_id: 2 }),
];
const NOVEMBER = [
  customer("C2", false, { unexplained: 3 }), customer("C3", true, { matched_id: 2 }),
  customer("C4", false, { unexplained: 2 }), customer("C5", false, { unexplained: 1 }),
  customer("C6", false, { unexplained: 3, ax_only: 3 }), customer("C7", false, { unexplained: 1, ax_only: 2 }),
];

function open(replies = {}) {
  window.history.replaceState(null, "", "/#/trends?period=2026-11&run=12");
  const api = fakeApi({
    "GET /api/v1/trends": { status: 200, body: POINTS },
    "GET /api/v1/runs/12/compare/8": { status: 200, body: COMPARE },
    "GET /api/v1/runs/8/customers": { status: 200, body: { items: OCTOBER, next_cursor: null } },
    "GET /api/v1/runs/12/customers": { status: 200, body: { items: NOVEMBER, next_cursor: null } },
    ...replies,
  });
  render(<TrendsScreen />);
  return api;
}

test("one place per month in the chart and the table, with a gap where match % is missing", async () => {
  const { container } = (() => { open(); return { container: document.body }; })();
  const table = await screen.findByRole("table", { name: "KPIs by month" });
  expect(within(table).getAllByRole("row").slice(1).map((r) => r.children[0]!.textContent)).toEqual(
    ["September 2026", "October 2026", "November 2026"]);
  // Two months have a match %, so two points; three months of 3DT-only and of AX-only bars.
  expect(container.querySelectorAll(".trend-chart svg circle")).toHaveLength(2);
  expect(container.querySelectorAll(".trend-chart svg rect")).toHaveLength(6);
  expect(within(table).getAllByRole("row")[1]!.textContent).toContain("–");
});

test("matched is by ID or vehicle, as on the dashboard card, and unknown without a vehicle figure", async () => {
  open({ "GET /api/v1/trends": { status: 200, body: [
    point("2026-10", null, { matched: 90 }), point("2026-11", 12, { matched: 97, name_matched: 8 }),
  ] } });
  const table = await screen.findByRole("table", { name: "KPIs by month" });
  const at = within(table).getAllByRole("columnheader").findIndex((h) => h.textContent === "Matched");
  expect(within(table).getAllByRole("row").slice(1).map((r) => r.children[at]!.textContent)).toEqual(["–", "105"]);
});

test("the comparison lists newly unexplained and resolved customers of the fixture pair", async () => {
  const api = open();
  const fresh = await screen.findByRole("list", { name: "New unexplained" });
  expect(within(fresh).getAllByRole("listitem").map((li) => li.textContent)).toEqual([expect.stringContaining("C2"), expect.stringContaining("C5"), expect.stringContaining("C7")]);
  const resolved = screen.getByRole("list", { name: "Resolved" });
  expect(within(resolved).getAllByRole("listitem").map((li) => li.textContent)).toEqual([expect.stringContaining("C3")]);
  expect(screen.getByText("4")).toBeTruthy();
  expect(api.calls.some((c) => c.path === "/api/v1/runs/12/compare/8")).toBe(true);
});

test("only months with a run can be compared", async () => {
  open();
  await screen.findByRole("list", { name: "Resolved" });
  const from = screen.getByLabelText("From") as HTMLSelectElement;
  expect([...from.options].map((o) => o.value)).toEqual(["2026-10", "2026-11"]);
  expect(from.value).toBe("2026-10");
  expect((screen.getByLabelText("To") as HTMLSelectElement).value).toBe("2026-11");
});

test("choosing other months asks for that comparison", async () => {
  const api = open({ "GET /api/v1/runs/8/compare/12": { status: 200, body: { devices: [], customers: [] } } });
  await screen.findByRole("list", { name: "Resolved" });
  fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-11" } });
  fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-10" } });
  await waitFor(() => expect(api.calls.some((c) => c.path === "/api/v1/runs/8/compare/12")).toBe(true));
});

test("a trend that fails to load says so", async () => {
  open({ "GET /api/v1/trends": { status: 500 } });
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
});

test("no months yet says so", async () => {
  open({ "GET /api/v1/trends": { status: 200, body: [] } });
  expect(await screen.findByText("No months yet")).toBeTruthy();
});

test("a month's customer rows that fail to load say so, instead of listing half the change", async () => {
  open({ "GET /api/v1/runs/8/customers": { status: 500, body: { title: "Server error" } } });
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
  expect(screen.queryByRole("list", { name: "New unexplained" })).toBeNull();
});

test("own categories have a column, with a dash for a month from before them", async () => {
  open({ "GET /api/v1/trends": { status: 200, body: [point("2026-10", 8, { own_category: null }), point("2026-11", 12, { own_category: 10 })] } });
  const table = await screen.findByRole("table", { name: "KPIs by month" });
  const at = within(table).getAllByRole("columnheader").findIndex((h) => h.textContent === "Own category");
  const cell = (month: RegExp) => within(within(table).getByRole("row", { name: month })).getAllByRole("cell")[at - 1]!.textContent;
  expect(cell(/October 2026/)).toBe("–");
  expect(cell(/November 2026/)).toBe("10");
});
