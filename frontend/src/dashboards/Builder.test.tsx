import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { initI18n } from "../i18n";
import type { Widget } from "./api";
import { DashboardScreen } from "./DashboardScreen";
import { ANALYST, REGISTRY, board, dashboards } from "./testing";

beforeEach(() => { initI18n("en"); });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

const answer = (config: Record<string, unknown>) => ({
  value: 34, previous: null, previous_reason: "no_earlier_month", better: "lower", rows_not_shown: 0, parts_add_up: true, as_of: "run",
  chart: config.chart ?? (config.break_down_by ? "bar" : "number"),
  rows: config.break_down_by ? [{ key: "FMC130", label: "FMC130", kind: "value", count: 34 }] : [],
  opens: { list: null, filters: {}, blank: [], count: 34 },
  ...(config.months ? {
    chart: config.chart ?? (config.break_down_by ? "table" : "bar"),
    months: [{ period: "2026-11", run_id: 12, value: 34, count: 34 }],
    table: config.break_down_by ? [{ key: "FMC130", label: "FMC130", kind: "value", counts: [34] }] : [],
  } : {}),
});

/** The editor with the builder on. The API answers each widget it is asked about. */
async function building(widgets: unknown[] = []) {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  api.replies["GET /api/v1/dashboard-measures"] = { status: 200, body: REGISTRY };
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets } }), headers: { ETag: '"b7"' } };
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets } }), headers: { ETag: '"b8"' } };
  api.replies["POST /api/v1/runs/12/filter-values"] = { status: 200, body: { values: [{ key: "C1", label: "Πελάτης Α", devices: 4 }], more: false, blank: 0 } };
  const served = globalThis.fetch;
  vi.stubGlobal("fetch", async (input: Request) => {
    if (input.url.endsWith("/widget-data")) {
      const asked = (await input.clone().json()) as { widgets: Widget[] };
      api.replies["POST /api/v1/runs/12/widget-data"] = { status: 200, body: { results: asked.widgets.map((w) =>
        ({ id: w.id, status: "ok", data: w.type === "measure" ? answer(w.config ?? {}) : { value: 5, previous: null } })) } };
    }
    return served(input);
  });
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  await screen.findByRole("button", { name: "Add widget" });
  return api;
}
const click = (name: string | RegExp, within_: HTMLElement = document.body) => fireEvent.click(within(within_).getByRole("button", { name }));
async function savedWidgets(api: Awaited<ReturnType<typeof building>>) {
  click("Save");
  await waitFor(() => expect(api.calls.some((c) => c.method === "PATCH")).toBe(true));
  return (api.calls.find((c) => c.method === "PATCH")!.body as { layout: { widgets: Widget[] } }).layout.widgets;
}
const options = (label: string) => within(screen.getByLabelText(label)).getAllByRole("option") as HTMLOptionElement[];
const choose = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

test("a user builds 'Unexplained by product' and sees it before saving", async () => {
  const api = await building();
  click("Add widget");
  click("Build your own", screen.getByRole("dialog", { name: "Add widget" }));
  choose("What to count", "unexplained");
  choose("Split by", "product");
  expect(await screen.findByRole("table", { name: "Unexplained by product" })).toBeTruthy();
  expect(await savedWidgets(api)).toEqual([
    { id: "measure-1", type: "measure", version: 1, config: { measure: "unexplained", break_down_by: "product" }, x: 0, y: 0, w: 4, h: 5 },
  ]);
});

test("a user shows 'Unexplained by product' for the last 6 months", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, x: 0, y: 0, w: 4, h: 5,
    config: { measure: "unexplained", break_down_by: "product", chart: "bar" } }]);
  click("Settings of Unexplained by product");
  choose("Months", "6");
  expect(await screen.findByRole("table", { name: "Unexplained by product · Last 6 months" })).toBeTruthy();
  const bars = options("Show as").find((o) => o.value === "bar")!;
  expect([bars.disabled, bars.textContent]).toEqual([true, "Bars: Months with a split are shown as a table"]);
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", break_down_by: "product", months: 6 });
});

test("a number that has no months says why, and changing to it drops them", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained", months: 12, chart: "bar" }, x: 0, y: 0, w: 4, h: 5 }]);
  click("Settings of Unexplained · Last 12 months");
  const number = options("Show as").find((o) => o.value === "number")!;
  expect(number.textContent).toBe("Number: Choose this month only to show one number");
  choose("What to count", "open_cases");
  expect(options("Months").find((o) => o.value === "12")!.textContent).toBe("Last 12 months: Open cases cannot be shown by month");
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "open_cases" });
});

test("the gallery has the ready-made widgets and the older types", async () => {
  const api = await building();
  click("Add widget");
  const ready = await screen.findByRole("list", { name: "Ready-made" });
  expect(within(ready).getAllByRole("button").map((b) => b.textContent)).toEqual([
    "Unexplained", "Unexplained by product", "Unexplained by customer", "New unexplained", "Unexplained for 2+ months by customer",
    "Match %", "3DT invoiced devices by outcome", "AX only by business line", "Unexplained and silent by company", "Open cases",
    "Unexplained · Last 12 months", "Unexplained by product · Last 6 months",
  ]);
  expect(within(screen.getByRole("list", { name: "Other widgets" })).getByRole("button", { name: "The last 12 months" })).toBeTruthy();
  click("Unexplained by customer", ready);
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", break_down_by: "customer", chart: "table", limit: 20 });
});

test("a choice that is not possible stays in view with its reason", async () => {
  await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained", filters: { region: "greece" } }, x: 0, y: 0, w: 4, h: 5 }]);
  click("Settings of Unexplained");
  const outcome = options("Split by").find((o) => o.value === "outcome")!;
  expect([outcome.disabled, outcome.textContent]).toEqual([true, "Outcome: Unexplained already means one outcome"]);
  const region = options("Split by").find((o) => o.value === "region")!;
  expect([region.disabled, region.textContent]).toEqual([true, "Region: There is already a filter for it"]);
  const bars = options("Show as").find((o) => o.value === "bar")!;
  expect([bars.disabled, bars.textContent]).toEqual([true, "Bars: Choose a split first"]);
  choose("What to count", "open_cases");
  expect(options("Split by").find((o) => o.value === "product")!.textContent).toBe("Product: Open cases cannot be split");
});

test("changing what is counted drops the settings it can't have", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, x: 0, y: 0, w: 4, h: 5,
    config: { measure: "td_devices", break_down_by: "outcome", chart: "table", filters: { region: "greece" }, blank: ["product"], title: "T" } }]);
  click("Settings of T");
  choose("What to count", "unexplained");
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", filters: { region: "greece" }, blank: ["product"], title: "T" });
});

test("filters: a customer by name, a fixed value from a list, and (blank)", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained" }, x: 0, y: 0, w: 4, h: 5 }]);
  click("Settings of Unexplained");
  click("Customer: Any");
  fireEvent.click(await screen.findByRole("button", { name: /Πελάτης Α/ }));
  choose("Region", "__blank");
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", filters: { customer: "C1" }, blank: ["region"] });
});

test("title, order and rows are under More; an empty title is left out", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained", break_down_by: "product" }, x: 0, y: 0, w: 4, h: 5 }]);
  click("Settings of Unexplained by product");
  expect(screen.getByLabelText("Title").getAttribute("placeholder")).toBe("Unexplained by product");
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Mine" } });
  expect(await screen.findByRole("heading", { name: "Mine" })).toBeTruthy();
  choose("Order", "label");
  fireEvent.change(screen.getByLabelText("Rows"), { target: { value: "99" } });
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", break_down_by: "product", title: "Mine", sort: "label", limit: 50 });
});

test("Esc closes the panel and gives focus back to the widget's settings button", async () => {
  await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained" }, x: 0, y: 0, w: 4, h: 5 }]);
  const gear = screen.getByRole("button", { name: "Settings of Unexplained" });
  gear.focus();
  fireEvent.click(gear);
  expect(screen.getByRole("dialog", { name: "Settings of Unexplained" })).toBeTruthy();
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
  await waitFor(() => expect(document.activeElement).toBe(gear));
});

test("an older widget keeps its own form, in the panel, with the picker for a customer", async () => {
  const api = await building([{ id: "k", type: "kpi_card", version: 1, config: { kpi: "unexplained" }, x: 0, y: 0, w: 2, h: 2 }]);
  fireEvent.click(await screen.findByRole("button", { name: "Settings of Unexplained" }));
  const panel = screen.getByRole("dialog");
  click("Customer: Any", panel);
  fireEvent.click(await screen.findByRole("button", { name: /Πελάτης Α/ }));
  click("Apply", panel);
  expect((await savedWidgets(api))[0]!.config).toEqual({ kpi: "unexplained", filters: { customer: "C1" } });
});

test("undo takes back a removal, redo repeats it, and Duplicate adds a copy", async () => {
  const api = await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained" }, x: 0, y: 0, w: 4, h: 5 }]);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Undo" }).disabled).toBe(true);
  click("Remove Unexplained");
  click("Undo");
  click("Redo");
  expect(screen.queryByRole("heading", { name: "Unexplained" })).toBeNull();
  click("Undo");
  click("Duplicate Unexplained");
  const widgets = await savedWidgets(api);
  expect(widgets.map((w) => [w.id, w.x, w.y])).toEqual([["m", 0, 0], ["measure-2", 4, 0]]);
});

test("leaving with unsaved changes asks; another month or no change does not", async () => {
  await building([{ id: "m", type: "measure", version: 1, config: { measure: "unexplained" }, x: 0, y: 0, w: 4, h: 5 }]);
  const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
  const go = (hash: string) => { window.location.hash = hash; window.dispatchEvent(new HashChangeEvent("hashchange")); };
  go("#/dashboards/7?period=2026-10&run=12");
  expect(ask).not.toHaveBeenCalled();
  fireEvent.keyDown(screen.getByRole("region", { name: "Unexplained" }), { key: "ArrowRight", shiftKey: true });
  go("#/dashboards/7?period=2026-11&run=12");
  expect(ask).not.toHaveBeenCalled();
  go("#/devices");
  expect(ask).toHaveBeenCalledWith("You have unsaved changes. Leave without saving them?");
  expect(window.location.hash).toBe("#/dashboards/7?period=2026-11&run=12");
});

test("while the builder is off the editor is as it was", async () => {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  api.replies["GET /api/v1/dashboard-measures"] = { status: 200, body: { ...REGISTRY, enabled: false } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  await waitFor(() => expect(api.calls.some((c) => c.path === "/api/v1/dashboard-measures")).toBe(true));
  expect(screen.getByLabelText("Widget to add")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Add widget" })).toBeNull();
});
