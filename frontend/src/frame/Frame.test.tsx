import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const ANALYST = { ...ME_ADMIN, display_name: "Ana", email: "ana@example.test",
  permissions: ["runs:read", "runs:create", "imports:read", "dashboards:read"] };

const run = (id: number, period: string, status: string) => ({
  id, period, status, published_at: null, ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [],
  created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null,
  published_by: null, engine_version: "1", rule_set_id: null, integrity_ok: true,
  integrity_failures: null, totals: null,
});

function signedIn() {
  return fakeApi({
    "GET /api/v1/auth/me": { status: 200, body: ANALYST },
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/dashboards": { status: 200, body: [] },
    "GET /api/v1/runs": { status: 200, body: { items: [run(14, "2026-12", "published"), run(12, "2026-11", "published")], next_cursor: null } },
  });
}

test("reloading a deep link opens that screen with its month and keeps its filters", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-11&run=12&outcome=unexplained");
  signedIn();
  render(<App />);

  expect(await screen.findByRole("heading", { level: 1, name: "Devices" })).toBeTruthy();
  const period = (await screen.findByLabelText("Period")) as HTMLSelectElement;
  expect(period.value).toBe("2026-11");
  expect(window.location.hash).toBe("#/devices?period=2026-11&run=12&outcome=unexplained");
});

test("an address that names no screen says the page was not found", async () => {
  window.history.replaceState(null, "", "/#/nowhere");
  signedIn();
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeTruthy();
  expect(screen.getByRole("navigation", { name: "Main" })).toBeTruthy();
});

test("the screens without a period, and the administration, have no period picker", async () => {
  window.history.replaceState(null, "", "/#/imports");
  signedIn();
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Imports" });
  await waitFor(() => expect(screen.queryByText("Ana")).toBeTruthy());
  expect(screen.queryByLabelText("Period")).toBeNull();
});

test("a user who may not read runs does not keep a month and run from the address", async () => {
  window.history.replaceState(null, "", "/#/admin/users?period=2026-11&run=12");
  fakeApi({
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, permissions: ["users:manage"] } },
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/users": { status: 200, body: [] },
    "GET /api/v1/roles": { status: 200, body: [] },
  });
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Administration" });
  await waitFor(() => expect(window.location.hash).toBe("#/admin/users"));
});
