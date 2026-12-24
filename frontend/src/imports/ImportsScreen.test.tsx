import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { ImportsScreen } from "./ImportsScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const UPLOADER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:create"] };
const READER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read"] };

function month(status = "open") {
  window.history.replaceState(null, "", "/#/imports?period=2026-11");
  return fakeApi({
    "GET /api/v1/periods": { status: 200, body: [{ period: "2026-11", status }] },
    "GET /api/v1/imports": { status: 200, body: { items: [], next_cursor: null } },
    "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } },
  });
}

test("someone who may add files gets the dropzone", async () => {
  month();
  render(<ImportsScreen me={UPLOADER} />);
  expect(await screen.findByLabelText(/Drop the month's files here/)).toBeTruthy();
});

test("someone without imports:create sees no dropzone", async () => {
  month();
  render(<ImportsScreen me={READER} />);
  await screen.findByLabelText("Month");
  expect(screen.queryByLabelText(/Drop the month's files here/)).toBeNull();
});

test("someone without imports:read gets no access", () => {
  render(<ImportsScreen me={{ ...ME_ADMIN, permissions: ["runs:read"] }} />);
  expect(screen.getByRole("heading", { name: "No access" })).toBeTruthy();
});

const batch = (id: number, status: string) => ({
  id, period: "2026-11", status, source_type: "unit_listing", original_filename: `units-${id}.xlsx`, size_bytes: 1,
  sha256: "s", ax_entity: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null,
  row_count: 100, rejected_count: 0, uploaded_by: 1, uploaded_at: "2026-12-01T08:00:00Z", confirmed_by: null,
  confirmed_at: null, superseded_by: null, column_match: null,
});

test("after a file is confirmed in its preview, the history and the sources reload", async () => {
  const api = month();
  api.replies["GET /api/v1/imports"] = { status: 200, body: { items: [batch(31, "needs_review")], next_cursor: null } };
  api.replies["GET /api/v1/imports/31/preview"] = { status: 200, body: {
    rows_read: 100, rows_rejected: 0, unique_devices: 100, blank_key_rows: 0, rows_per_sheet: { Units: 100 },
    issues_by_code: [], previous: null } };
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 200, body: batch(31, "ready") };
  render(<ImportsScreen me={{ ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:confirm", "runs:read"] }} />);

  expect(await screen.findByText("Unit listing: Missing")).toBeTruthy();
  fireEvent.click(await screen.findByRole("button", { name: "Review units-31.xlsx" }));
  api.replies["GET /api/v1/imports"] = { status: 200, body: { items: [batch(31, "ready")], next_cursor: null } };
  fireEvent.click(await screen.findByRole("button", { name: "Confirm" }));

  expect(await screen.findByText("Unit listing: Ready")).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull());
  expect(screen.getByRole("row", { name: /units-31\.xlsx Unit listing Confirmed/ })).toBeTruthy();
});

test("the month's files are asked for that month", async () => {
  const api = month();
  render(<ImportsScreen me={READER} />);
  expect(await screen.findByText("No files for this month yet")).toBeTruthy();
  expect(api.calls.find((c) => c.path === "/api/v1/imports")?.query).toBe("?period=2026-11&limit=200");
});

test("on a month change the previous month's files are not shown while the new ones load", async () => {
  const api = month();
  api.replies["GET /api/v1/periods"] = { status: 200, body: [{ period: "2026-11", status: "open" }, { period: "2026-10", status: "open" }] };
  api.replies["GET /api/v1/imports"] = { status: 200, body: { items: [batch(31, "needs_review")], next_cursor: null } };
  render(<ImportsScreen me={{ ...ME_ADMIN, permissions: ["imports:read", "periods:read", "runs:read"] }} />);
  await screen.findByRole("button", { name: "Review units-31.xlsx" });

  const served = globalThis.fetch;
  let release = () => undefined as void;
  const gate = new Promise<void>((r) => { release = r; });
  vi.stubGlobal("fetch", async (input: Request) => {
    if (new URL(input.url).pathname === "/api/v1/imports") await gate;
    return served(input);
  });
  fireEvent.change(screen.getByLabelText("Month"), { target: { value: "2026-10" } });

  await waitFor(() => expect(screen.queryByRole("button", { name: "Review units-31.xlsx" })).toBeNull());
  expect(within(screen.getByRole("list", { name: "Sources of the month" })).queryByText(/Ready/)).toBeNull();
  release();
});
