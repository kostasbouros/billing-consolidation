import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { initI18n } from "../i18n";
import type { Reply } from "../testing/fakeApi";
import type { Widget } from "./api";
import { DashboardScreen } from "./DashboardScreen";
import { ANALYST, REGISTRY, board, dashboards } from "./testing";

beforeEach(() => { initI18n("en"); });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const widget = (config: Record<string, unknown>, extra: Record<string, unknown> = {}) =>
  ({ type: "measure", version: 1, config, names: [], why: "Because.", ...extra });
const name = (text: string, options: [string, string][], extra: Record<string, unknown> = {}) =>
  ({ dimension: "customer", text, key: options.length === 1 ? options[0]![0] : null, more: false,
    options: options.map(([key, label]) => ({ key, label, devices: 2 })), ...extra });
const ready = (widgets: unknown[], extra: Record<string, unknown> = {}): Reply =>
  ({ status: 200, body: { status: "ready", error: null, widgets, refused: [], not_possible: [], left_out: 0, ...extra } });

/** The editor with "Ask the AI" open. The answer to the request is `reply`. */
async function asking(reply: Reply, ai = true) {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  api.replies["GET /api/v1/dashboard-measures"] = { status: 200, body: { ...REGISTRY, ai } };
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets: [] } }), headers: { ETag: '"b7"' } };
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets: [] } }), headers: { ETag: '"b8"' } };
  api.replies["POST /api/v1/dashboard-proposals"] = { status: 202, body: { id: 5 } };
  api.replies["GET /api/v1/dashboard-proposals/5"] = reply;
  api.replies["POST /api/v1/runs/12/filter-values"] = { status: 200, body: { values: [{ key: "C9", label: "BETA", devices: 4 }], more: false, blank: 0 } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  click(await screen.findByRole("button", { name: "Add widget" }));
  if (ai) click("Ask the AI");
  return api;
}
const click = (what: string | HTMLElement) => fireEvent.click(typeof what === "string" ? screen.getByRole("button", { name: what }) : what);
function ask(text = "Unexplained devices by product") {
  fireEvent.change(screen.getByLabelText("What do you want to see?"), { target: { value: text } });
  click("Ask");
}
async function savedWidgets(api: Awaited<ReturnType<typeof asking>>) {
  click("Save");
  await waitFor(() => expect(api.calls.some((c) => c.method === "PATCH")).toBe(true));
  return (api.calls.find((c) => c.method === "PATCH")!.body as { layout: { widgets: Widget[] } }).layout.widgets;
}

test("what is asked is sent with the run and the language, and the ticked widgets are added as one step", async () => {
  const api = await asking(ready([
    widget({ measure: "unexplained", break_down_by: "product", months: 6, filters: { region: "greece" } }),
    widget({ measure: "match_pct" }),
    widget({ measure: "ax_only" }),
    { type: "top_customers_by_gap", version: 1, config: { n: 10 }, names: [], why: "Who has the largest gap." },
  ]));
  expect(screen.getByText(/The text you type is sent to the AI provider/)).toBeTruthy();
  ask();
  const list = await screen.findByRole("list", { name: "Proposed widgets" });
  expect(api.calls.find((c) => c.path === "/api/v1/dashboard-proposals")!.body)
    .toEqual({ run_id: 12, text: "Unexplained devices by product", lang: "en" });
  const first = within(list).getAllByRole("listitem")[0]!;
  expect(first.textContent).toContain("Unexplained by product · Last 6 months");
  expect(first.textContent).toContain("Invoice region Greece");
  expect(first.textContent).toContain("Because.");
  fireEvent.click(within(list).getByRole("checkbox", { name: "AX only" }));
  click("Add 3 widgets to the dashboard");
  expect(screen.queryByRole("dialog")).toBeNull();
  click("Undo");
  expect(screen.getByText("This dashboard has no widgets yet.", { exact: false })).toBeTruthy();
  click("Redo");
  const saved = await savedWidgets(api);
  expect(saved.map((w) => [w.type, w.w, w.h])).toEqual([["measure", 6, 8], ["measure", 3, 4], ["top_customers_by_gap", 5, 5]]);
  expect(saved[0]!.config).toEqual({ measure: "unexplained", break_down_by: "product", months: 6, filters: { region: "greece" } });
});

test("a name that fits one customer is shown by its name", async () => {
  await asking(ready([widget({ measure: "unexplained", filters: { customer: "C1" } }, { names: [name("alpha", [["C1", "ALPHA SA"]])] })]));
  ask();
  expect((await screen.findByRole("list", { name: "Proposed widgets" })).textContent).toContain("Customer ALPHA SA");
});

test("a name that fits several is chosen first, once for every widget that has it", async () => {
  const two = name("alpha", [["C1", "ALPHA SA"], ["C2", "ALPHA LTD"]]);
  const api = await asking(ready([widget({ measure: "unexplained" }, { names: [two] }), widget({ measure: "ax_only" }, { names: [two] })]));
  ask();
  const box = await screen.findByRole<HTMLInputElement>("checkbox", { name: "Unexplained" });
  expect([box.disabled, box.checked]).toEqual([true, false]);
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Add to dashboard" }).disabled).toBe(true);
  fireEvent.change(screen.getAllByLabelText("Customer: which one is “alpha”?")[0]!, { target: { value: "C2" } });
  expect([box.disabled, box.checked]).toEqual([false, true]);
  click("Add 2 widgets to the dashboard");
  expect((await savedWidgets(api)).map((w) => w.config)).toEqual([
    { measure: "unexplained", filters: { customer: "C2" } }, { measure: "ax_only", filters: { customer: "C2" } },
  ]);
});

test("a name that is not found is picked from the run's own", async () => {
  const api = await asking(ready([widget({ measure: "unexplained", filters: { region: "greece" } }, { names: [name("beto", [])] })]));
  ask();
  expect(await screen.findByText("“beto” was not found in this month. Choose a value to add this widget.")).toBeTruthy();
  click("Customer: Any");
  fireEvent.click(await screen.findByRole("button", { name: /BETA/ }));
  click("Add 1 widget to the dashboard");
  expect((await savedWidgets(api))[0]!.config).toEqual({ measure: "unexplained", filters: { region: "greece", customer: "C9" } });
});

test("what could not be done is listed with its reason", async () => {
  await asking(ready([], {
    refused: [{ type: "measure", measure: "open_cases", reason: "breakdown_not_allowed" }, { type: "measure", measure: "profit", reason: "unknown_choice" }],
    not_possible: [{ what: "Revenue", why: "There are no euro amounts." }], left_out: 2,
  }));
  ask();
  const list = await screen.findByRole("list", { name: "Not possible" });
  expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Revenue: There are no euro amounts.", "Open cases: Open cases cannot be split", "One widget: It is not one of the portal’s choices",
    "2 more widgets were left out: 8 is the most for one request.",
  ]);
  expect(screen.getByRole("status").textContent).toBe("No widget fits this request.");
  expect(screen.queryByRole("button", { name: /to the dashboard|Add to dashboard/ })).toBeNull();
});

test("while it waits it says so, and looks again until there is an answer", async () => {
  const api = await asking({ status: 200, body: { status: "waiting", widgets: [], refused: [], not_possible: [], left_out: 0 } });
  ask();
  expect((await screen.findByText("Choosing widgets…")).getAttribute("role")).toBe("status");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Ask" }).disabled).toBe(true);
  api.replies["GET /api/v1/dashboard-proposals/5"] = ready([widget({ measure: "unexplained" })]);
  expect(await screen.findByRole("checkbox", { name: "Unexplained" }, { timeout: 4000 })).toBeTruthy();
});

test.each([
  [409, "Your last request is not answered yet. Try again in a moment."],
  [429, "You have used today’s 20 requests. Try again tomorrow, or build the widget yourself."],
  [500, "The AI could not be asked. Try again, or build the widget yourself."],
])("a refused request (%i) says why and keeps the text", async (status, text) => {
  const api = await asking(ready([]));
  api.replies["POST /api/v1/dashboard-proposals"] = { status, body: { title: "x" } };
  ask();
  expect((await screen.findByRole("alert")).textContent).toBe(text);
  expect(screen.getByLabelText<HTMLTextAreaElement>("What do you want to see?").value).toBe("Unexplained devices by product");
});

test("a failed answer says why, and the person can ask again", async () => {
  await asking({ status: 200, body: { status: "failed", error: "no key", widgets: [], refused: [], not_possible: [], left_out: 0 } });
  ask();
  expect((await screen.findByRole("alert")).textContent).toBe("The AI did not answer: no key");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Ask" }).disabled).toBe(false);
});

test("it is not offered while the AI is off", async () => {
  await asking(ready([]), false);
  expect(screen.getByRole("button", { name: "Build your own" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Ask the AI" })).toBeNull();
});
