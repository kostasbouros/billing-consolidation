import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { loadDashboard, saveDashboard, useWidgetData, type Widget } from "./api";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const KPI: Widget = { id: "k1", type: "kpi_card", version: 1, config: { kpi: "devices" }, x: 0, y: 0, w: 2, h: 2 };
const dashboard = (layout = { widgets: [KPI] }) => ({
  id: 7, name: "Mine", kind: "own", owner_id: 3, editable: true, layout, schema_version: 1,
});

test("loading a dashboard keeps its version tag", async () => {
  fakeApi({ "GET /api/v1/dashboards/7": { status: 200, body: dashboard(), headers: { ETag: '"v1"' } } });
  const answer = await loadDashboard(7);
  expect(answer).toEqual({ ok: true, dashboard: dashboard(), etag: '"v1"' });
});

test("a dashboard that can't be seen comes back as its status", async () => {
  fakeApi({ "GET /api/v1/dashboards/7": { status: 404, body: { title: "Not found", status: 404 } } });
  expect(await loadDashboard(7)).toEqual({ ok: false, status: 404, message: "Not found" });
});

test("saving sends the version tag it was loaded with and returns the new one", async () => {
  const api = fakeApi({ "PATCH /api/v1/dashboards/7": { status: 200, body: dashboard(), headers: { ETag: '"v2"' } } });
  const answer = await saveDashboard(7, '"v1"', { name: "Renamed" });
  expect(answer).toEqual({ ok: true, dashboard: dashboard(), etag: '"v2"' });
  expect(api.headers[0]!.get("If-Match")).toBe('"v1"');
  expect(api.calls[0]!.body).toEqual({ name: "Renamed" });
});

test("a save someone else got in first is a 412 with the server's words", async () => {
  fakeApi({ "PATCH /api/v1/dashboards/7": {
    status: 412, body: { title: "The dashboard was changed by someone else; reload it and try again", status: 412 },
  } });
  expect(await saveDashboard(7, '"v1"', { name: "x" })).toEqual({
    ok: false, status: 412, message: "The dashboard was changed by someone else; reload it and try again",
  });
});

function Probe({ run, widgets }: { run?: number; widgets: Widget[] }) {
  const { results, error } = useWidgetData(run, widgets);
  if (error) return <p>error: {error}</p>;
  if (!results) return <p>loading</p>;
  return <p>{Object.entries(results).map(([id, r]) => `${id}=${r.status}`).join(",")}</p>;
}

test("widget data asks once for every widget's type, version and config, not its place", async () => {
  const api = fakeApi({ "POST /api/v1/runs/12/widget-data": {
    status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 5, previous: null } }] },
  } });
  render(<Probe run={12} widgets={[KPI]} />);
  expect(await screen.findByText("k1=ok")).toBeTruthy();
  expect(api.calls).toHaveLength(1);
  expect(api.calls[0]!.body).toEqual({ widgets: [{ id: "k1", type: "kpi_card", version: 1, config: { kpi: "devices" } }] });
});

test("a run without results says so, not zeros", async () => {
  fakeApi({ "POST /api/v1/runs/12/widget-data": { status: 409, body: { title: "The run has no results; it is failed", status: 409 } } });
  render(<Probe run={12} widgets={[KPI]} />);
  expect(await screen.findByText("error: noResults")).toBeTruthy();
});

test("without a run nothing is asked", async () => {
  const api = fakeApi();
  render(<Probe widgets={[KPI]} />);
  expect(await screen.findByText("error: noRun")).toBeTruthy();
  expect(api.calls).toHaveLength(0);
});

test("moving a widget doesn't ask again; changing its settings does", async () => {
  const api = fakeApi({ "POST /api/v1/runs/12/widget-data": {
    status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 5, previous: null } }] },
  } });
  const { rerender } = render(<Probe run={12} widgets={[KPI]} />);
  await screen.findByText("k1=ok");
  rerender(<Probe run={12} widgets={[{ ...KPI, x: 4 }]} />);
  await new Promise((r) => setTimeout(r, 20));
  expect(api.calls).toHaveLength(1);
  rerender(<Probe run={12} widgets={[{ ...KPI, config: { kpi: "unexplained" } }]} />);
  await vi.waitFor(() => expect(api.calls).toHaveLength(2));
});

test("a run the user can't read (an unpublished one for a Viewer) reads as no run", async () => {
  fakeApi({ "POST /api/v1/runs/12/widget-data": { status: 404, body: { title: "Not found", status: 404 } } });
  render(<Probe run={12} widgets={[KPI]} />);
  expect(await screen.findByText("error: noRun")).toBeTruthy();
});

function RetryProbe({ widgets }: { widgets: Widget[] }) {
  const { results, retry } = useWidgetData(12, widgets);
  return (
    <>
      <p>{widgets.map((w) => `${w.id}=${results?.[w.id]?.status ?? "loading"}`).join(",")}</p>
      <button type="button" onClick={() => retry("k2")}>again</button>
    </>
  );
}
const FAILED = { id: "k2", status: "error", error: "timeout", data: null };
const both = { "POST /api/v1/runs/12/widget-data": {
  status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 5 } }, FAILED] },
} };

test("retry asks for that widget only and keeps the others", async () => {
  const api = fakeApi(both);
  render(<RetryProbe widgets={[KPI, { ...KPI, id: "k2" }]} />);
  await screen.findByText("k1=ok,k2=error");
  api.replies["POST /api/v1/runs/12/widget-data"] = { status: 200, body: { results: [{ id: "k2", status: "ok", data: { value: 6 } }] } };
  fireEvent.click(screen.getByRole("button", { name: "again" }));
  expect(screen.getByText("k1=ok,k2=loading")).toBeTruthy();
  expect(await screen.findByText("k1=ok,k2=ok")).toBeTruthy();
  expect(api.calls).toHaveLength(2);
  expect(api.calls[1]!.body).toEqual({ widgets: [{ id: "k2", type: "kpi_card", version: 1, config: { kpi: "devices" } }] });
});

test("a retry that gets no answer shows the error again", async () => {
  const api = fakeApi(both);
  render(<RetryProbe widgets={[KPI, { ...KPI, id: "k2" }]} />);
  await screen.findByText("k1=ok,k2=error");
  api.replies["POST /api/v1/runs/12/widget-data"] = { status: 500 };
  fireEvent.click(screen.getByRole("button", { name: "again" }));
  expect(await screen.findByText("k1=ok,k2=error")).toBeTruthy();
});

test("an answer to a retry is dropped once the widget's settings have changed", async () => {
  const api = fakeApi(both);
  const { rerender } = render(<RetryProbe widgets={[KPI, { ...KPI, id: "k2" }]} />);
  await screen.findByText("k1=ok,k2=error");
  let answer: ((r: Response) => void) | undefined;
  const reply = globalThis.fetch;
  vi.stubGlobal("fetch", () => new Promise<Response>((r) => { answer = r; }));
  fireEvent.click(screen.getByRole("button", { name: "again" }));
  await vi.waitFor(() => expect(answer).toBeDefined());
  vi.stubGlobal("fetch", reply);
  rerender(<RetryProbe widgets={[KPI, { ...KPI, id: "k2", config: { kpi: "unexplained" } }]} />);
  await screen.findByText("k1=ok,k2=error");
  answer!(new Response(JSON.stringify({ results: [{ id: "k2", status: "ok", data: { value: 6 } }] }),
    { status: 200, headers: { "content-type": "application/json" } }));
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.getByText("k1=ok,k2=error")).toBeTruthy();
  expect(api.calls).toHaveLength(2);
});
