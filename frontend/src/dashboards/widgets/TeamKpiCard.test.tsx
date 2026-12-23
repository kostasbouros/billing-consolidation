import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { WidgetView } from "./WidgetView";

afterEach(cleanup);

const AT = "period=2026-11&run=12";
function show(kpi: string, data: Record<string, unknown>, permissions = ["runs:read"], filters: Record<string, string> = {}) {
  const widget = { id: "w1", type: "kpi_card", version: 1, config: { kpi, filters }, x: 0, y: 0, w: 4, h: 4 };
  render(<WidgetView widget={widget} result={{ id: "w1", status: "ok", data }} period="2026-11" run={12} permissions={permissions} />);
}
const href = (name: string | RegExp) => screen.queryByRole("link", { name })?.getAttribute("href") ?? null;

test("fewer is better for a count, and the word says so beside the colour", () => {
  show("stuck_unexplained", { value: 12, previous: 15, better: "lower" });
  expect(screen.getByText("−3 from the previous month", { exact: false }).className).toBe("change better");
  expect(screen.getByText("better")).toBeTruthy();
  cleanup();
  show("stuck_unexplained", { value: 15, previous: 12, better: "lower" });
  expect(screen.getByText("worse")).toBeTruthy();
  cleanup();
  show("stuck_unexplained", { value: 15, previous: 15, better: "lower" });
  expect(screen.getByText("No change from the previous month")).toBeTruthy();
});

test("match % rises for the better, in points, and opens the unmatched devices", () => {
  show("match_pct", { value: 62.13, unmatched: 64, previous: 60.5, better: "higher" });
  expect(screen.getByText("62,13%")).toBeTruthy();
  expect(screen.getByText("+1,63 points from the previous month", { exact: false })).toBeTruthy();
  expect(screen.getByText("better")).toBeTruthy();
  expect(screen.getByText("64 devices not matched")).toBeTruthy();
  expect(href("Match %")).toBe(`#/devices?${AT}&list=unmatched`);
});

test("without an earlier month there is a dash, not a zero, and nothing to open", () => {
  show("new_unexplained", { value: null, resolved: null, previous: null, better: "lower" });
  expect(screen.getAllByText("—")).toHaveLength(2);
  expect(screen.getByText("Change from the previous month: —")).toBeTruthy();
  expect(screen.queryByRole("link")).toBeNull();
});

test("new and resolved each open their own list, with the card's filters", () => {
  show("new_unexplained", { value: 19, resolved: 7, previous: null, better: "lower" }, undefined, { region: "greece" });
  expect(href("New unexplained")).toBe(`#/devices?${AT}&list=new_unexplained&region=greece`);
  expect(href(/7 resolved/)).toBe(`#/devices?${AT}&list=resolved_unexplained&region=greece`);
});

test.each([
  ["silent_unexplained", "Unexplained and silent", "/devices"],
  ["probable_swaps", "Probable swaps", "/devices"],
  ["customers_gap", "Customers with a gap", "/customers"],
  ["overdue_lines", "Overdue AX lines", "/reconciliation/overdue"],
  ["active_not_billed", "Active units not billed", "/reconciliation/active-units"],
])("%s opens the list it counts", (kpi, name, path) => {
  show(kpi, { value: 7, previous: null, better: "lower", days: 90, total: 108 });
  expect(href(name)).toBe(`#${path}?${AT}&list=${kpi}`);
});

test("cases: counts for everyone, links only for those who may read them", () => {
  const data = { value: 3, overdue: 1, previous: null, better: "lower" };
  show("open_cases", data);
  expect(screen.getByText("1 past its due date")).toBeTruthy();
  expect(screen.getByText("As of today")).toBeTruthy();
  expect(screen.queryByRole("link")).toBeNull();
  cleanup();
  show("open_cases", data, ["cases:read"]);
  expect(href("Open cases")).toBe(`#/cases?${AT}&list=live_cases`);
  expect(href(/1 past/)).toBe(`#/cases?${AT}&list=overdue_cases`);
});
