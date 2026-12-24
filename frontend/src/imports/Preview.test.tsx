import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { Preview } from "./Preview";
import type { Batch } from "./useBatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const batch = (id: number, status: string): Batch => ({
  id, period: "2026-11", status, source_type: "invoice_3dt", original_filename: `invoice-${id}.xlsx`,
  size_bytes: 10, sha256: "s", ax_entity: null, sheet_names: null, header_row: null, detected_period: null,
  snapshot_at: null, row_count: null, rejected_count: null, uploaded_by: 1, uploaded_at: "2026-12-01T08:00:00Z",
  confirmed_by: null, confirmed_at: null, superseded_by: null, column_match: null,
});

const PREVIEW = {
  rows_read: 17776, rows_rejected: 3, unique_devices: 17690, blank_key_rows: 12,
  rows_per_sheet: { Greece: 15000, International: 2776 },
  issues_by_code: [{ severity: "warning", code: "blank_key", count: 12 }, { severity: "error", code: "bad_date", count: 3 }],
  previous: { period: "2026-10", batch_ids: [5], new_devices: 140, removed_devices: 52, new_companies: 4 },
};

function withPreview(status = 200, body: unknown = PREVIEW) {
  return fakeApi({ "GET /api/v1/imports/31/preview": { status, body } });
}

test("the preview shows the counts apart, rows per sheet, issues and the change from last month", async () => {
  withPreview();
  render(<Preview batch={batch(31, "needs_review")} canConfirm onChanged={vi.fn()} />);

  const counts = await screen.findByRole("list", { name: "Counts of invoice-31.xlsx" });
  expect(within(counts).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Rows read17.776", "Rows rejected3", "Unique devices17.690", "Rows with no device key12",
  ]);
  expect(screen.getByRole("row", { name: "Greece 15.000" })).toBeTruthy();
  expect(screen.getByRole("row", { name: "International 2.776" })).toBeTruthy();
  expect(screen.getByRole("row", { name: "Warning blank_key 12" })).toBeTruthy();
  expect(screen.getByRole("row", { name: "Error bad_date 3" })).toBeTruthy();
  expect(screen.getByText("Against October 2026: 140 new devices, 52 removed, 4 new companies")).toBeTruthy();
});

test("with no earlier month the preview says so", async () => {
  withPreview(200, { ...PREVIEW, previous: null });
  render(<Preview batch={batch(31, "needs_review")} canConfirm onChanged={vi.fn()} />);
  expect(await screen.findByText("No earlier month to compare")).toBeTruthy();
});

test("a file not read yet says so", async () => {
  withPreview(409, { title: "The import has not been loaded yet", status: 409 });
  render(<Preview batch={batch(31, "validating")} canConfirm onChanged={vi.fn()} />);
  expect(await screen.findByText("Not read yet")).toBeTruthy();
});

test("confirm posts and tells the screen", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 200, body: batch(31, "ready") };
  const onChanged = vi.fn();
  render(<Preview batch={batch(31, "needs_review")} canConfirm onChanged={onChanged} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
  expect(api.calls.filter((c) => c.method === "POST").map((c) => c.path)).toEqual(["/api/v1/imports/31/confirm"]);
});

test("a refused confirm shows the server's reason", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 409, body: { title: "The period is locked", status: 409 } };
  const onChanged = vi.fn();
  render(<Preview batch={batch(31, "needs_review")} canConfirm onChanged={onChanged} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm" }));
  expect((await screen.findByRole("alert")).textContent).toBe("The period is locked");
  expect(onChanged).not.toHaveBeenCalled();
});

test("with a confirmed file of the same source, the action replaces it first, then confirms", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/7/supersede"] = { status: 200, body: batch(7, "superseded") };
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 200, body: batch(31, "ready") };
  const onChanged = vi.fn();
  render(<Preview batch={batch(31, "needs_review")} ready={batch(7, "ready")} canConfirm onChanged={onChanged} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm and replace import #7" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
  expect(api.calls.filter((c) => c.method === "POST").map((c) => [c.path, c.body])).toEqual([
    ["/api/v1/imports/7/supersede", { by: 31 }],
    ["/api/v1/imports/31/confirm", undefined],
  ]);
});

test("a refused replace stops before confirming", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/7/supersede"] = { status: 409, body: { title: "The period is locked", status: 409 } };
  render(<Preview batch={batch(31, "needs_review")} ready={batch(7, "ready")} canConfirm onChanged={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm and replace import #7" }));
  expect((await screen.findByRole("alert")).textContent).toBe("The period is locked");
  expect(api.calls.some((c) => c.path.endsWith("/confirm"))).toBe(false);
});

test("without imports:confirm there is no button", async () => {
  withPreview();
  render(<Preview batch={batch(31, "needs_review")} canConfirm={false} onChanged={vi.fn()} />);
  await screen.findByRole("list", { name: "Counts of invoice-31.xlsx" });
  expect(screen.queryByRole("button")).toBeNull();
});

test("a refused confirm tells the screen to read the month again, and the review stays open", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 409, body: { title: "The period is locked", status: 409 } };
  const onChanged = vi.fn();
  const onRefused = vi.fn();
  render(<Preview batch={batch(31, "needs_review")} canConfirm onChanged={onChanged} onRefused={onRefused} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(onRefused).toHaveBeenCalledOnce());
  expect(onChanged).not.toHaveBeenCalled();
});

test("replaced but not confirmed: the screen reads the month again, so the old file is no longer offered", async () => {
  const api = withPreview();
  api.replies["POST /api/v1/imports/7/supersede"] = { status: 200, body: batch(7, "superseded") };
  api.replies["POST /api/v1/imports/31/confirm"] = { status: 409, body: { title: "The period is locked", status: 409 } };
  const onRefused = vi.fn();
  render(<Preview batch={batch(31, "needs_review")} ready={batch(7, "ready")} canConfirm onChanged={vi.fn()} onRefused={onRefused} />);
  fireEvent.click(await screen.findByRole("button", { name: "Confirm and replace import #7" }));
  expect((await screen.findByRole("alert")).textContent).toBe("The period is locked");
  expect(onRefused).toHaveBeenCalledOnce();
});
