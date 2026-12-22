import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { DashboardScreen } from "./DashboardScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

export const ANALYST = { ...ME_ADMIN, id: 3, permissions: ["dashboards:read", "dashboards:create", "dashboards:share", "runs:read"] };
const KPI = { id: "k1", type: "kpi_card", version: 1, config: { kpi: "unexplained" }, x: 0, y: 0, w: 2, h: 2 };
export const board = (id: number, extra: Record<string, unknown> = {}) => ({
  id, name: id === 1 ? "Default" : `Board ${id}`, kind: id === 1 ? "default" : "own", owner_id: id === 1 ? null : 3,
  editable: true, layout: { widgets: [KPI] }, schema_version: 1, ...extra,
});

export function dashboards(hash: string) {
  window.history.replaceState(null, "", `/#${hash}`);
  return fakeApi({
    "GET /api/v1/dashboards": { status: 200, body: [
      { id: 7, name: "Board 7", kind: "own", owner_id: 3, editable: true },
      { id: 1, name: "Default", kind: "default", owner_id: null, editable: true },
    ] },
    "GET /api/v1/dashboards/1": { status: 200, body: board(1), headers: { ETag: '"d1"' } },
    "GET /api/v1/dashboards/7": { status: 200, body: board(7), headers: { ETag: '"b7"' } },
    "GET /api/v1/dashboard-widgets": { status: 200, body: [] },
    "POST /api/v1/runs/12/widget-data": { status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 34, previous: null } }] } },
    "POST /api/v1/runs/13/widget-data": { status: 200, body: { results: [{ id: "k1", status: "ok", data: { value: 40, previous: 34 } }] } },
  });
}

test("the dashboards screen opens the user's default with its widgets for the month's run", async () => {
  dashboards("/dashboards?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByRole("heading", { level: 1, name: "Default" })).toBeTruthy();
  expect(await screen.findByText("34")).toBeTruthy();
});

test("a dashboard's own address opens that one", async () => {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByRole("heading", { level: 1, name: "Board 7" })).toBeTruthy();
  expect(api.calls.some((c) => c.path === "/api/v1/dashboards/1")).toBe(false);
});

test("a dashboard the user can't see is not found", async () => {
  dashboards("/dashboards/99?run=12");
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByRole("heading", { name: "Dashboard not found" })).toBeTruthy();
});

test("without a run the widgets say there is no published run", async () => {
  const api = dashboards("/dashboards?period=2026-11");
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByText("No published run for this month")).toBeTruthy();
  expect(api.calls.some((c) => c.path.endsWith("/widget-data"))).toBe(false);
});

test("a run without results says so instead of zeros", async () => {
  const api = dashboards("/dashboards?period=2026-11&run=12");
  api.replies["POST /api/v1/runs/12/widget-data"] = { status: 409, body: { title: "The run has no results; it is failed", status: 409 } };
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByText("This month's run has no results")).toBeTruthy();
});

test("picking another month's run asks for that run's data", async () => {
  dashboards("/dashboards?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  await screen.findByText("34");
  act(() => {
    window.history.replaceState(null, "", "/#/dashboards?period=2026-12&run=13");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("40")).toBeTruthy();
});

test("someone without dashboards:read gets no access", () => {
  render(<DashboardScreen me={{ ...ME_ADMIN, permissions: ["runs:read"] }} />);
  expect(screen.getByRole("heading", { name: "No access" })).toBeTruthy();
});

test("the API not answering says so", async () => {
  dashboards("/dashboards/7?run=12");
  vi.stubGlobal("fetch", async () => { throw new TypeError("network"); });
  render(<DashboardScreen me={ANALYST} />);
  await waitFor(() => expect(screen.getByText("Cannot reach the API, try again")).toBeTruthy());
});
