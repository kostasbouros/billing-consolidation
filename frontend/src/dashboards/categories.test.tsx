import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { initI18n } from "../i18n";
import { DistributorsProvider } from "../imports/DistributorNames";
import { CategoriesProvider } from "../rules/categories";
import type { Widget } from "./api";
import { AskAi } from "./AskAi";
import { DashboardScreen } from "./DashboardScreen";
import { ANALYST, CATALOGUE, REGISTRY, board, dashboards } from "./testing";
import { WidgetSettings } from "./WidgetSettings";
import { WidgetView } from "./widgets/WidgetView";

// The categories users made (ADR 0016) as a split and a filter. The server sends keys; the names
// come from GET /rule-categories, in the interface's language.
const CATEGORIES = [
  { key: "g1", name_el: "Όμιλος", name_en: "Group", in_use: true },
  { key: "g0", name_el: "Παλιά", name_en: "Old", in_use: false },
];
beforeEach(() => { initI18n("en"); });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  initI18n("en");
  window.history.replaceState(null, "", "/");
});

const api = (known: unknown[] = CATEGORIES) => {
  const fake = dashboards("/dashboards/7?period=2026-11&run=12");
  fake.replies["GET /api/v1/rule-categories"] = { status: 200, body: known };
  return fake;
};
const shown = (node: ReactNode) => render(<CategoriesProvider on>{node}</CategoriesProvider>);

const SPLIT: Widget = { id: "m1", type: "measure", version: 1, x: 0, y: 0, w: 6, h: 7,
  config: { measure: "devices", break_down_by: "category", filters: { region: "greece" } } };
const answer = { id: "m1", status: "ok" as const, data: {
  value: 188, previous: null, previous_reason: "no_earlier_month", better: null, chart: "bar", rows_not_shown: 0, parts_add_up: true, as_of: "run",
  rows: [{ key: "g1", label: "Group", kind: "value", count: 44 }, { key: null, label: null, kind: "blank", count: 144 }],
  opens: { list: null, filters: { region: "greece" }, blank: [], count: 188 } } };

test.each([["en", "Group", "All devices by category"], ["el", "Όμιλος", "Όλες οι συσκευές ανά κατηγορία"]])(
  "in %s a split by category names each part and opens its devices", async (language, name, title) => {
    initI18n(language as "en");
    api();
    shown(<WidgetView widget={SPLIT} result={answer} period="2026-11" run={12} permissions={[]} />);
    const link = await screen.findByRole("link", { name });
    expect(link.getAttribute("href")).toBe("#/devices?period=2026-11&run=12&region=greece&category=g1");
    expect(screen.getByRole("table", { name: title })).toBeTruthy();
  });

test("several months by category name each row", async () => {
  api();
  shown(<WidgetView widget={{ ...SPLIT, config: { ...SPLIT.config, months: 3 } }} period="2026-11" run={12} permissions={[]}
    result={{ ...answer, data: { ...answer.data, chart: "table", months: [{ period: "2026-11", run_id: 12, value: 44, count: 44 }],
      table: [{ key: "g1", label: "as the server calls it", kind: "value", counts: [44] }] } }} />);
  expect(await screen.findByRole("rowheader", { name: "Group" })).toBeTruthy();
});

test("a filter by category reads as its name", async () => {
  api();
  shown(<WidgetView widget={{ ...SPLIT, config: { measure: "devices", filters: { category: "g1" } } }} result={answer} period="2026-11" run={12} permissions={[]} />);
  expect(await screen.findByText("Category Group")).toBeTruthy();
});

test("the builder offers the categories by name, those deleted last, and saves the key", async () => {
  const fake = api();
  fake.replies["GET /api/v1/dashboard-measures"] = { status: 200, body: REGISTRY };
  fake.replies["GET /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets: [{ ...SPLIT, config: { measure: "td_devices" } }] } }), headers: { ETag: '"b7"' } };
  fake.replies["PATCH /api/v1/dashboards/7"] = { status: 200, body: board(7), headers: { ETag: '"b8"' } };
  fake.replies["POST /api/v1/runs/12/widget-data"] = { status: 200, body: { results: [answer] } };
  shown(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  fireEvent.click(await screen.findByRole("button", { name: /^Settings/ }));
  const pick = await screen.findByLabelText("Category");
  expect(within(pick).getAllByRole("option").map((o) => o.textContent)).toEqual(["Any", "Group", "Old (deleted)", "(blank)"]);
  fireEvent.change(pick, { target: { value: "g1" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(fake.calls.some((c) => c.method === "PATCH")).toBe(true));
  const saved = fake.calls.find((c) => c.method === "PATCH")!.body as { layout: { widgets: Widget[] } };
  expect(saved.layout.widgets[0]!.config!.filters).toEqual({ category: "g1" });
});

test("an older widget's settings offer the categories too, and none until one exists", async () => {
  api();
  const kpi: Widget = { id: "k1", type: "kpi_card", version: 1, x: 0, y: 0, w: 2, h: 2, config: { kpi: "devices" } };
  const applied = vi.fn();
  const form = <WidgetSettings widget={kpi} type={CATALOGUE[0] as never} name="K" onApply={applied} onCancel={() => undefined} />;
  shown(form);
  await waitFor(() => expect(within(screen.getByLabelText("Category")).getAllByRole("option")).toHaveLength(3));
  fireEvent.change(screen.getByLabelText("Category"), { target: { value: "g1" } });
  fireEvent.click(screen.getByRole("button", { name: "Apply" }));
  expect(applied).toHaveBeenCalledWith({ kpi: "devices", filters: { category: "g1" } });
  cleanup();
  api([]);
  shown(form);
  expect(screen.queryByLabelText("Category")).toBeNull();
});

test("a deleted category is marked in a widget's filter and rows, as its name may be in use again", async () => {
  api([{ ...CATEGORIES[0], name_en: "Group" }, { ...CATEGORIES[1], name_en: "Group" }]);
  shown(<WidgetView widget={{ ...SPLIT, config: { ...SPLIT.config, filters: { category: "g0" } } }} period="2026-11" run={12} permissions={[]}
    result={{ ...answer, data: { ...answer.data, rows: [{ key: "g1", label: "Group", kind: "value", count: 44 }, { key: "g0", label: "Group", kind: "value", count: 3 }] } }} />);
  expect(await screen.findByText("Category Group (deleted)")).toBeTruthy();
  expect(screen.getAllByRole("rowheader").map((r) => r.textContent)).toEqual(["Group", "Group (deleted)"]);
});

test("a category the AI could not find in the month is picked from the user's own", async () => {
  const fake = api();
  fake.replies["POST /api/v1/dashboard-proposals"] = { status: 202, body: { id: 1 } };
  fake.replies["GET /api/v1/dashboard-proposals/1"] = { status: 200, body: { status: "ready", error: null, refused: [], not_possible: [], left_out: 0,
    widgets: [{ type: "measure", version: 1, config: { measure: "td_devices" }, why: "Because.",
      names: [{ dimension: "category", text: "Gruop", key: null, more: false, options: [] }] }] } };
  const added = vi.fn();
  shown(<AskAi registry={REGISTRY as never} run={12} onAdd={added} pollMs={1} />);
  fireEvent.change(screen.getByLabelText("What do you want to see?"), { target: { value: "devices in Gruop" } });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));
  const pick = await screen.findByLabelText("Category: which one is “Gruop”?");
  expect(within(pick).getAllByRole("option").map((o) => o.textContent)).toEqual(["Choose…", "Group", "Old (deleted)"]);
  fireEvent.change(pick, { target: { value: "g1" } });
  fireEvent.click(screen.getByRole("button", { name: "Add 1 widget to the dashboard" }));
  expect(added.mock.calls[0]![0][0].config).toEqual({ measure: "td_devices", filters: { category: "g1" } });
});

test("a split by distributor names each part, also the devices with none, and opens its devices", async () => {
  const fake = api();
  fake.replies["GET /api/v1/distributors"] = { status: 200, body: [{ id: 2, name: "Kenya", region: null, removed: false }] };
  const config = { measure: "devices", break_down_by: "distributor", filters: {} };
  const rows = [{ key: "2", label: "An older name", kind: "value", count: 44 }, { key: null, label: null, kind: "blank", count: 144 }];
  const view = (more: object, data: object) => render(<DistributorsProvider on><WidgetView widget={{ ...SPLIT, config: { ...config, ...more } }}
    result={{ ...answer, data: { ...answer.data, opens: { list: null, filters: {}, blank: [], count: 188 }, ...data } }} period="2026-11" run={12} permissions={[]} /></DistributorsProvider>);
  view({}, { rows });
  expect((await screen.findByRole("link", { name: "Kenya" })).getAttribute("href")).toBe("#/devices?period=2026-11&run=12&distributor=2");
  expect(screen.getByRole("link", { name: "No distributor" }).getAttribute("href")).toBe("#/devices?period=2026-11&run=12&blank=distributor");
  expect(screen.getByRole("table", { name: "All devices by distributor" })).toBeTruthy();
  cleanup();
  view({ months: 3 }, { chart: "table", months: [{ period: "2026-11", run_id: 12, value: 188, count: 188 }], table: rows.map((r) => ({ ...r, counts: [r.count] })) });
  expect(await screen.findByRole("rowheader", { name: "Kenya" })).toBeTruthy();
  expect(screen.getByRole("rowheader", { name: "No distributor" })).toBeTruthy();
  cleanup();
  view({ break_down_by: null, filters: { distributor: "2" } }, { rows: [], chart: "number" });
  expect(await screen.findByText("Distributor Kenya")).toBeTruthy();
});

test("the settings offer the distributors by name and save the id", async () => {
  api().replies["GET /api/v1/distributors"] = { status: 200, body: [{ id: 2, name: "Kenya", region: null, removed: false }] };
  const applied = vi.fn();
  const kpi: Widget = { id: "k1", type: "kpi_card", version: 1, x: 0, y: 0, w: 2, h: 2, config: { kpi: "devices" } };
  render(<DistributorsProvider on><WidgetSettings widget={kpi} type={CATALOGUE[0] as never} name="K" onApply={applied} onCancel={() => undefined} /></DistributorsProvider>);
  fireEvent.change(await screen.findByLabelText("Distributor"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Apply" }));
  expect(applied).toHaveBeenCalledWith({ kpi: "devices", filters: { distributor: "2" } });
});
