import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { ExportButton } from "./ExportButton";

afterEach(() => { cleanup(); vi.useRealTimers(); });

const ME = { id: 2, email: "a@example.test", display_name: "A", csrf_token: "c", mfa: "ok" as const };
const MANAGER = { ...ME, permissions: ["runs:read", "exports:create"] };
const VIEWER = { ...ME, permissions: ["runs:read"] };
const job = (status: string, more: object = {}) => ({
  status: 200,
  body: { id: 5, run_id: 12, format: "csv", view: "overdue", region: "international", status,
    file_name: null, rows: null, error: null, ...more },
});

async function tick(ms: number) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
}

test("hidden without exports:create", () => {
  fakeApi();
  render(<ExportButton me={VIEWER} runId={12} format="csv" view="overdue" />);
  expect(screen.queryByRole("button", { name: "Export" })).toBeNull();
});

test("sends the chosen region and shows the download when the export is ready", async () => {
  vi.useFakeTimers();
  const api = fakeApi({ "POST /api/v1/runs/12/exports": { status: 202, body: { export_id: 5 } }, "GET /api/v1/exports/5": job("queued") });
  render(<ExportButton me={MANAGER} runId={12} format="csv" view="overdue" pollMs={1000} />);
  fireEvent.change(screen.getByLabelText("Invoice region"), { target: { value: "international" } });
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await tick(0);
  expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ format: "csv", view: "overdue", region: "international" });
  expect(screen.getByText("Preparing the export…")).toBeTruthy();
  api.replies["GET /api/v1/exports/5"] = job("succeeded", { file_name: "overdue.csv", rows: 7 });
  await tick(1000);
  const link = screen.getByRole("link", { name: /overdue\.csv/ });
  expect(link.getAttribute("href")).toBe("/api/v1/exports/5/download");
  expect(link.textContent).toContain("7");
});

test("a failed export shows the server's error", async () => {
  vi.useFakeTimers();
  fakeApi({ "POST /api/v1/runs/12/exports": { status: 202, body: { export_id: 5 } }, "GET /api/v1/exports/5": job("failed", { error: "Disk full" }) });
  render(<ExportButton me={MANAGER} runId={12} format="xlsx" view={null} pollMs={1000} />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await tick(0);
  expect(screen.getByText(/Disk full/)).toBeTruthy();
});

test("leaving the screen stops the checking", async () => {
  vi.useFakeTimers();
  const api = fakeApi({ "POST /api/v1/runs/12/exports": { status: 202, body: { export_id: 5 } }, "GET /api/v1/exports/5": job("running") });
  const { unmount } = render(<ExportButton me={MANAGER} runId={12} format="xlsx" view={null} pollMs={1000} />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await tick(0);
  const asked = api.calls.filter((c) => c.path === "/api/v1/exports/5").length;
  unmount();
  await tick(5000);
  expect(api.calls.filter((c) => c.path === "/api/v1/exports/5").length).toBe(asked);
});

test("a refused export says why", async () => {
  fakeApi({ "POST /api/v1/runs/12/exports": { status: 409, body: { type: "about:blank", title: "The run has no results; it is failed", status: 409 } } });
  render(<ExportButton me={MANAGER} runId={12} format="xlsx" view={null} />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  expect(await screen.findByText(/The run has no results/)).toBeTruthy();
});

test("a status check the server refuses stops and says so", async () => {
  vi.useFakeTimers();
  const api = fakeApi({ "POST /api/v1/runs/12/exports": { status: 202, body: { export_id: 5 } },
    "GET /api/v1/exports/5": { status: 404, body: { type: "about:blank", title: "Not found", status: 404 } } });
  render(<ExportButton me={MANAGER} runId={12} format="xlsx" view={null} pollMs={1000} />);
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await tick(0);
  expect(screen.getByText(/The export failed: Not found/)).toBeTruthy();
  await tick(5000);
  expect(api.calls.filter((c) => c.path === "/api/v1/exports/5")).toHaveLength(1);
});
