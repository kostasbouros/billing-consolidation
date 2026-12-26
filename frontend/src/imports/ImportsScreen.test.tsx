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
    "GET /api/v1/distributors": { status: 200, body: [] },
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
  sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null,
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

const CONFIRMER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:confirm", "runs:read"] };
const invoice = (id: number, status: string) => ({ ...batch(id, status), source_type: "invoice_3dt", original_filename: `invoice-${id}.xlsx` });
const preview = { status: 200, body: {
  rows_read: 1, rows_rejected: 0, unique_devices: 1, blank_key_rows: 0, rows_per_sheet: {}, issues_by_code: [], previous: null } };
const files = (...items: unknown[]) => ({ status: 200, body: { items, next_cursor: null } });

test("a second invoice of the month is confirmed beside the first, not in its place", async () => {
  const api = month();
  api.replies["GET /api/v1/imports"] = files(invoice(32, "needs_review"), invoice(31, "ready"));
  api.replies["GET /api/v1/imports/32/preview"] = preview;
  render(<ImportsScreen me={CONFIRMER} />);
  fireEvent.click(await screen.findByRole("button", { name: "Review invoice-32.xlsx" }));
  expect(await screen.findByRole("button", { name: "Confirm" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: /replace/ })).toBeNull();
  expect(screen.getByText(/The month already has a confirmed file of this kind/)).toBeTruthy();
});

test("confirm all confirms every file that waits, and names one that was refused", async () => {
  const api = month();
  api.replies["GET /api/v1/imports"] = files(invoice(33, "needs_review"), invoice(32, "needs_review"), invoice(31, "ready"), batch(30, "failed"));
  api.replies["POST /api/v1/imports/33/confirm"] = { status: 409, body: { title: "The period is locked", status: 409 } };
  api.replies["POST /api/v1/imports/32/confirm"] = { status: 200, body: invoice(32, "ready") };
  render(<ImportsScreen me={CONFIRMER} />);
  expect(await screen.findByText("2 files wait to be confirmed. A run uses only confirmed files.")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Confirm all 2 files" }));
  expect(await screen.findByText("1 file confirmed.")).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toBe("invoice-33.xlsx was not confirmed: The period is locked");
  expect(api.calls.filter((c) => c.method === "POST").map((c) => c.path)).toEqual(["/api/v1/imports/33/confirm", "/api/v1/imports/32/confirm"]);
});

test.each([
  ["one file only", CONFIRMER, "open", 1],
  ["a locked month", CONFIRMER, "locked", 2],
  ["someone who may not confirm", READER, "open", 2],
])("no confirm all for %s", async (_, me, status, n) => {
  const api = month(status);
  api.replies["GET /api/v1/imports"] = files(...[33, 32].slice(0, n).map((id) => invoice(id, "needs_review")));
  render(<ImportsScreen me={me} />);
  await screen.findByRole("button", { name: "Review invoice-33.xlsx" });
  expect(screen.queryByRole("button", { name: /Confirm all/ })).toBeNull();
});

const KENYA = { status: 200, body: [{ id: 1, name: "Kenya", region: null, removed: false }] };
const ALL = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:create", "imports:confirm", "runs:read"] };

test("with distributors on the list, a file without one says so where it is read", async () => {
  const api = month();
  api.replies["GET /api/v1/distributors"] = KENYA;
  api.replies["GET /api/v1/imports"] = files(invoice(32, "needs_review"));
  api.replies["GET /api/v1/imports/32/preview"] = preview;
  render(<ImportsScreen me={ALL} />);
  expect(await screen.findByLabelText("Distributor of invoice-32.xlsx")).toBeTruthy();
  expect(screen.getByText("1 invoice has no distributor. Choose it in the month's files.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Review invoice-32.xlsx" }));
  expect(await screen.findByText("This file has no distributor. Choose it in the month's files, if it is of one only.")).toBeTruthy();
});

test("in a locked month the distributor is shown and cannot be changed", async () => {
  const api = month("locked");
  api.replies["GET /api/v1/distributors"] = KENYA;
  api.replies["GET /api/v1/imports"] = files({ ...invoice(32, "ready"), distributor_id: 1 });
  render(<ImportsScreen me={ALL} />);
  expect(await screen.findByRole("cell", { name: "Kenya" })).toBeTruthy();
  expect(screen.queryByLabelText("Distributor of invoice-32.xlsx")).toBeNull();
});

test("a distributor list that does not load says so", async () => {
  const api = month();
  api.replies["GET /api/v1/distributors"] = { status: 500 };
  render(<ImportsScreen me={ALL} />);
  expect(await screen.findByText("The distributors could not be loaded. Reload to try again.")).toBeTruthy();
});
