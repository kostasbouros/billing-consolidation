import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN } from "../testing/fakeApi";
import { ANALYST, dashboards } from "./testing";
import { DashboardScreen } from "./DashboardScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

test("the dashboards screen opens the user's default with its widgets for the month's run", async () => {
  dashboards("/dashboards?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByRole("heading", { level: 1, name: "Default" })).toBeTruthy();
  expect(await screen.findByText("34")).toBeTruthy();
});

test("each widget is a named region the keyboard can reach, so one that overflows can be scrolled", async () => {
  dashboards("/dashboards?period=2026-11&run=12");
  render(<DashboardScreen me={ANALYST} />);
  const widget = await screen.findByRole("region", { name: "Unexplained" });
  expect(widget.getAttribute("tabindex")).toBe("0");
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
  expect(screen.queryByText("Loading…")).toBeNull(); // the widgets say why too, not "loading" for ever
});

test("a run without results says so instead of zeros", async () => {
  const api = dashboards("/dashboards?period=2026-11&run=12");
  api.replies["POST /api/v1/runs/12/widget-data"] = { status: 409, body: { title: "The run has no results; it is failed", status: 409 } };
  render(<DashboardScreen me={ANALYST} />);
  expect(await screen.findByText("This month's run has no results")).toBeTruthy();
  await waitFor(() => expect(screen.queryByText("Loading…")).toBeNull());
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
