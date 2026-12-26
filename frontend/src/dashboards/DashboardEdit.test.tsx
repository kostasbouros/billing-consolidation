import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { DashboardScreen } from "./DashboardScreen";
import { ANALYST, KPI, board, dashboards } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const AUDITOR = { ...ANALYST, permissions: ["dashboards:read", "runs:read"] };

async function editing(hash = "/dashboards/7?period=2026-11&run=12") {
  const api = dashboards(hash);
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 200, body: board(7), headers: { ETag: '"b8"' } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  return api;
}
/** A key pressed on the widget itself, as after Tab. */
const key = (k: string, shiftKey = false) => fireEvent.keyDown(screen.getByRole("region", { name: "Unexplained" }), { key: k, shiftKey });
const saved = (api: ReturnType<typeof dashboards>) => api.calls.filter((c) => c.method === "PATCH");

test("a dashboard the user can't change has no Edit", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: board(7, { kind: "shared", owner_id: 5, editable: false }), headers: { ETag: '"b7"' } };
  render(<DashboardScreen me={AUDITOR} />);
  await screen.findByRole("heading", { level: 1, name: "Board 7" });
  expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
});

test("while editing, each widget's tools carry its name in view, so buttons that wrap can't hide which widget it is", async () => {
  await editing();
  const tools = screen.getByRole("toolbar", { name: "Arrange Unexplained" });
  expect(tools.firstElementChild?.tagName).not.toBe("BUTTON");
  expect(tools.firstElementChild?.textContent).toBe("Unexplained");
});

test("moving a widget with an arrow key and saving sends the new place with the version tag", async () => {
  const api = await editing();
  key("ArrowRight");
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(1));
  const i = api.calls.indexOf(saved(api)[0]!);
  expect(api.headers[i]!.get("If-Match")).toBe('"b7"');
  expect(saved(api)[0]!.body).toEqual({ layout: { widgets: [{ ...KPI, x: 1 }] } });
  expect(await screen.findByRole("button", { name: "Edit" })).toBeTruthy();
});

test("Shift and an arrow key change the width and height, and a widget can be removed", async () => {
  const api = await editing();
  key("ArrowRight", true);
  key("ArrowDown", true);
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(1));
  expect(saved(api)[0]!.body).toEqual({ layout: { widgets: [{ ...KPI, w: 3, h: 3 }] } });
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  fireEvent.click(screen.getByRole("button", { name: "Remove Unexplained" }));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(2));
  expect(saved(api)[1]!.body).toEqual({ layout: { widgets: [] } });
});

test("a widget is added from the catalogue at the bottom", async () => {
  const api = await editing();
  const picker = screen.getByLabelText("Widget to add");
  await within(picker).findByRole("option", { name: "KPI card" });
  expect(within(picker).getAllByRole("option").map((o) => o.textContent)).toEqual([
    "KPI card", "Where the 3DT invoice lands", "Customers with the largest gap", "The last 12 months",
  ]);
  fireEvent.change(picker, { target: { value: "outcome_bar" } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(1));
  const widgets = (saved(api)[0]!.body as { layout: { widgets: unknown[] } }).layout.widgets;
  expect(widgets[1]).toMatchObject({ type: "outcome_bar", version: 1, config: {}, x: 0, y: 2, w: 6, h: 4 });
});

test("a widget's settings set its KPI and filters; empty ones are left out", async () => {
  const api = await editing();
  fireEvent.click(await screen.findByRole("button", { name: "Settings of Unexplained" }));
  const form = screen.getByRole("form", { name: "Settings of Unexplained" });
  expect(within(within(form).getByLabelText("Invoice region")).getAllByRole("option").map((o) => o.textContent))
    .toEqual(["Any", "Greece", "International"]);
  fireEvent.change(within(form).getByLabelText("KPI"), { target: { value: "ax_only" } });
  fireEvent.change(within(form).getByLabelText("Invoice region"), { target: { value: "greece" } });
  fireEvent.change(within(form).getByLabelText("Customer"), { target: { value: " 542655552 " } });
  fireEvent.click(within(form).getByRole("button", { name: "Apply" }));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(1));
  expect(saved(api)[0]!.body).toEqual({ layout: { widgets: [
    { ...KPI, config: { kpi: "ax_only", filters: { customer: "542655552", region: "greece" } } },
  ] } });
});

test("a top-customers widget takes how many to list, within the catalogue's limits", async () => {
  const api = dashboards("/dashboards/7?run=12");
  const top = { id: "t1", type: "top_customers_by_gap", version: 1, config: { n: 10 }, x: 0, y: 0, w: 5, h: 5 };
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: board(7, { layout: { widgets: [top] } }), headers: { ETag: '"b7"' } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  fireEvent.click(await screen.findByRole("button", { name: "Settings of Customers with the largest gap" }));
  const count = screen.getByLabelText("How many");
  expect([count.getAttribute("min"), count.getAttribute("max")]).toEqual(["1", "50"]);
});

test("a save someone else got in first keeps the edits until Reload", async () => {
  const api = await editing();
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 412, body: { title: "The dashboard was changed by someone else; reload it and try again", status: 412 } };
  fireEvent.click(screen.getByRole("button", { name: "Remove Unexplained" }));
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Someone else saved this dashboard");
  expect(screen.queryByRole("heading", { name: "Unexplained" })).toBeNull(); // still removed: the edit is kept
  fireEvent.click(screen.getByRole("button", { name: "Reload" }));
  expect(await screen.findByRole("heading", { name: "Unexplained" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Edit" })).toBeTruthy();
});

test("saving the default makes the user's own copy, and the next save is of the copy", async () => {
  const api = dashboards("/dashboards?period=2026-11&run=12");
  api.replies["PATCH /api/v1/dashboards/1"] = { status: 200, body: board(9, { kind: "default", name: "Default" }), headers: { ETag: '"c9"' } };
  api.replies["GET /api/v1/dashboards/9"] = { status: 200, body: board(9, { kind: "default", name: "Default" }), headers: { ETag: '"c9"' } };
  api.replies["PATCH /api/v1/dashboards/9"] = { status: 200, body: board(9, { kind: "default", name: "Default" }), headers: { ETag: '"c10"' } };
  const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  key("ArrowRight", true);
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(window.location.hash).toBe("#/dashboards/9?period=2026-11&run=12"));
  expect(ask).not.toHaveBeenCalled(); // the changes are saved, so leaving the default loses nothing
  fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
  key("ArrowDown");
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(api.calls.some((c) => c.method === "PATCH" && c.path === "/api/v1/dashboards/9")).toBe(true));
  const i = api.calls.findIndex((c) => c.method === "PATCH" && c.path === "/api/v1/dashboards/9");
  expect(api.headers[i]!.get("If-Match")).toBe('"c9"');
});

test("another refusal shows the server's words", async () => {
  const api = await editing();
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 409, body: { title: "You already have your own copy of the default", status: 409 } };
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect((await screen.findByRole("alert")).textContent).toBe("You already have your own copy of the default");
});

test("Cancel puts the saved layout back and sends nothing", async () => {
  const api = await editing();
  fireEvent.click(screen.getByRole("button", { name: "Remove Unexplained" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(await screen.findByRole("heading", { name: "Unexplained" })).toBeTruthy();
  expect(saved(api)).toHaveLength(0);
});

test("the resize handles are not offered to screen readers in English; the arrow keys do that job", async () => {
  await editing();
  expect(document.querySelector('[aria-label^="Resize"]')).toBeNull();
});

test("a save answered after the user opened another dashboard doesn't land on it", async () => {
  const api = await editing();
  let answer: (r: Response) => void = () => undefined;
  const served = globalThis.fetch;
  vi.stubGlobal("fetch", async (input: Request) => {
    if (input.method === "PATCH") return new Promise<Response>((r) => { answer = r; });
    return served(input);
  });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  window.history.replaceState(null, "", "/#/dashboards/1?period=2026-11&run=12");
  window.dispatchEvent(new HashChangeEvent("hashchange"));
  expect(await screen.findByRole("heading", { level: 1, name: "Default" })).toBeTruthy();
  answer(new Response(JSON.stringify(board(7)), { status: 200, headers: { "content-type": "application/json", ETag: '"b8"' } }));
  await new Promise((r) => setTimeout(r, 30));
  expect(screen.getByRole("heading", { level: 1, name: "Default" })).toBeTruthy();
  expect(api.calls.filter((c) => c.method === "PATCH")).toHaveLength(0); // the stand-in above took it
});

test("there are no arrow buttons; a line says how to drag and which keys do the same", async () => {
  await editing();
  const tools = screen.getByRole("toolbar", { name: "Arrange Unexplained" });
  await within(tools).findByRole("button", { name: "Settings of Unexplained" });
  expect(within(tools).getAllByRole("button").map((b) => b.getAttribute("aria-label")))
    .toEqual(["Settings of Unexplained", "Duplicate Unexplained", "Remove Unexplained"]);
  const widget = screen.getByRole("region", { name: "Unexplained" });
  expect(document.getElementById(widget.getAttribute("aria-describedby")!)!.textContent).toMatch(/^Drag a widget to move it/);
});

test("a click on a widget opens its settings; a drag, a link or a key in a box does not", async () => {
  const api = await editing();
  await screen.findByRole("button", { name: "Settings of Unexplained" });
  const widget = screen.getByRole("region", { name: "Unexplained" });
  const form = () => screen.queryByRole("form", { name: "Settings of Unexplained" });
  fireEvent.pointerDown(widget, { clientX: 10, clientY: 10 });
  fireEvent.click(widget, { clientX: 90, clientY: 10 });
  expect(form()).toBeNull();
  fireEvent.click(await within(widget).findByRole("link", { name: "Unexplained" }));
  expect(form()).toBeNull();
  fireEvent.pointerDown(widget, { clientX: 10, clientY: 10 });
  fireEvent.click(widget, { clientX: 11, clientY: 10 });
  expect(form()).toBeTruthy();
  fireEvent.keyDown(within(form()!).getByLabelText("Customer"), { key: "ArrowRight" });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(saved(api)).toHaveLength(1));
  expect(saved(api)[0]!.body).toEqual({ layout: { widgets: [KPI] } });
});

test("while viewing, the arrow keys are left alone", async () => {
  dashboards("/dashboards/7?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  await screen.findByRole("region", { name: "Unexplained" });
  expect(key("ArrowDown")).toBe(true); // not prevented: it scrolls
});

test("without the builder too, the settings open beside the dashboard, not cut off inside the widget", async () => {
  await editing();
  fireEvent.click(await screen.findByRole("button", { name: "Settings of Unexplained" }));
  const panel = screen.getByRole("dialog", { name: "Settings of Unexplained" });
  expect(within(panel).getByLabelText("KPI")).toBeTruthy();
  expect(within(screen.getByRole("region", { name: "Unexplained" })).queryByRole("form")).toBeNull();
});
