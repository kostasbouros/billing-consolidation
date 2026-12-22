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
// Hand-written: C2 (0 → 3) and C5 (none → 1) are newly unexplained, C3 (2 → 0) is resolved,
// C4 (1 → 2) was unexplained already and is neither.
const COMPARE = {
  devices: [{ from_outcome: "unexplained", to_outcome: "matched_id", devices: 4 }],
  customers: [
    { customer_key: "C2", customer_from_ax: false, from_gap: 0, to_gap: 3, change: 3 },
    { customer_key: "C5", customer_from_ax: false, from_gap: null, to_gap: 1, change: 1 },
    { customer_key: "C3", customer_from_ax: true, from_gap: 2, to_gap: 0, change: -2 },
    { customer_key: "C4", customer_from_ax: false, from_gap: 1, to_gap: 2, change: 1 },
  ],
};

function open(replies = {}) {
  window.history.replaceState(null, "", "/#/trends?period=2026-11&run=12");
  const api = fakeApi({
    "GET /api/v1/trends": { status: 200, body: POINTS },
    "GET /api/v1/runs/12/compare/8": { status: 200, body: COMPARE },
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

test("the comparison lists newly unexplained and resolved customers of the fixture pair", async () => {
  const api = open();
  const fresh = await screen.findByRole("list", { name: "New unexplained" });
  expect(within(fresh).getAllByRole("listitem").map((li) => li.textContent)).toEqual([expect.stringContaining("C2"), expect.stringContaining("C5")]);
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
  await waitFor(() => expect(api.calls.at(-1)!.path).toBe("/api/v1/runs/8/compare/12"));
});

test("a trend that fails to load says so", async () => {
  open({ "GET /api/v1/trends": { status: 500 } });
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
});

test("no months yet says so", async () => {
  open({ "GET /api/v1/trends": { status: 200, body: [] } });
  expect(await screen.findByText("No months yet")).toBeTruthy();
});
