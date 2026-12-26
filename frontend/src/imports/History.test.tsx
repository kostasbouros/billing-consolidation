import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { History } from "./History";
import type { Batch } from "./useBatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const batch = (id: number, status: string, extra: Partial<Batch> = {}): Batch => ({
  id, period: "2026-11", status, source_type: "invoice_3dt", original_filename: `invoice-${id}.xlsx`,
  size_bytes: 10, sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null,
  snapshot_at: null, row_count: 17776, rejected_count: 3, uploaded_by: 1, uploaded_at: "2026-12-01T08:05:00Z",
  confirmed_by: null, confirmed_at: null, superseded_by: null, column_match: null, ...extra,
});

const issue = (id: number) => ({ id, severity: "warning", code: "blank_key", message: `Row ${id} has no IMEI`,
  sheet: "Greece", row: id + 1, column: "IMEI" });

test("an empty month says so", () => {
  render(<History batches={[]} canDownload={false} onReview={vi.fn()} />);
  expect(screen.getByText("No files for this month yet")).toBeTruthy();
});

test("a failed list says so", () => {
  render(<History batches="failed" canDownload={false} onReview={vi.fn()} />);
  expect(screen.getByRole("alert").textContent).toBe("The month's files could not be loaded");
});

test("each file shows its source, stage, rows and when it came, in Athens time", () => {
  render(<History batches={[batch(31, "ready"), batch(30, "superseded", { source_type: "ax", original_filename: "ax.xlsx", row_count: null, rejected_count: null })]}
    canDownload={false} onReview={vi.fn()} />);
  expect(screen.getByRole("row", { name: /invoice-31\.xlsx 3DT invoice Confirmed 17\.776 3 01\/12\/2026 10:05/ })).toBeTruthy();
  expect(screen.getByRole("row", { name: /ax\.xlsx AX agreements Replaced – – 01\/12\/2026 10:05/ })).toBeTruthy();
});

test("a file's issues open on demand, page by page", async () => {
  const api = fakeApi({ "GET /api/v1/imports/31/issues": { status: 200, body: { items: [issue(1), issue(2)], next_cursor: "c2" } } });
  render(<History batches={[batch(31, "needs_review")]} canDownload={false} onReview={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Issues of invoice-31.xlsx" }));

  const list = await screen.findByRole("table", { name: "Issues of invoice-31.xlsx" });
  expect(within(list).getByRole("row", { name: "Warning blank_key Row 1 has no IMEI Greece, row 2, IMEI" })).toBeTruthy();

  api.replies["GET /api/v1/imports/31/issues"] = { status: 200, body: { items: [issue(3)], next_cursor: null } };
  fireEvent.click(screen.getByRole("button", { name: "More issues" }));
  expect(await within(list).findByText("Row 3 has no IMEI")).toBeTruthy();
  expect(api.calls.map((c) => c.query)).toEqual(["?limit=200", "?limit=200&cursor=c2"]);
  expect(screen.queryByRole("button", { name: "More issues" })).toBeNull();
});

test("a file with no issues says so", async () => {
  fakeApi({ "GET /api/v1/imports/31/issues": { status: 200, body: { items: [], next_cursor: null } } });
  render(<History batches={[batch(31, "ready")]} canDownload={false} onReview={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Issues of invoice-31.xlsx" }));
  expect(await screen.findByText("No issues")).toBeTruthy();
});

test("the original can be downloaded only with imports:download", () => {
  const { unmount } = render(<History batches={[batch(31, "ready")]} canDownload={false} onReview={vi.fn()} />);
  expect(screen.queryByRole("link", { name: "Download invoice-31.xlsx" })).toBeNull();
  unmount();
  render(<History batches={[batch(31, "ready")]} canDownload onReview={vi.fn()} />);
  expect(screen.getByRole("link", { name: "Download invoice-31.xlsx" }).getAttribute("href")).toBe("/api/v1/imports/31/download");
});

test("a file waiting for review can be opened for review", () => {
  const onReview = vi.fn();
  render(<History batches={[batch(31, "needs_review"), batch(30, "ready")]} canDownload={false} onReview={onReview} />);
  expect(screen.queryByRole("button", { name: "Review invoice-30.xlsx" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Review invoice-31.xlsx" }));
  expect(onReview).toHaveBeenCalledWith(31);
});

test("the files sort by a header, and an open file keeps its issues under it", async () => {
  fakeApi({ "GET /api/v1/imports/31/issues": { status: 200, body: { items: [], next_cursor: null } } });
  render(<History batches={[batch(31, "ready", { row_count: 5 }), batch(30, "ready", { row_count: 40 }), batch(29, "failed", { row_count: null })]}
    canDownload={false} onReview={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Issues of invoice-31.xlsx" }));
  await screen.findByText("No issues");
  const names = () => screen.getAllByRole("row").slice(1).map((r) => /invoice-\d+|No issues/.exec(r.textContent!)![0]);
  fireEvent.click(screen.getByRole("button", { name: "Rows" }));
  expect(names()).toEqual(["invoice-31", "No issues", "invoice-30", "invoice-29"]);
  fireEvent.click(screen.getByRole("button", { name: "Rows" }));
  expect(names()).toEqual(["invoice-30", "invoice-31", "No issues", "invoice-29"]);
});

const DISTRIBUTORS = [{ id: 1, name: "Kenya", region: null, removed: false }, { id: 2, name: "Brinks", region: null, removed: true }];

test("each file shows its distributor, also a removed one, and an AX file has none", () => {
  render(<History canDownload={false} onReview={vi.fn()} distributors={DISTRIBUTORS} batches={[
    batch(31, "ready", { distributor_id: 1 }), batch(30, "ready", { distributor_id: 2 }), batch(29, "ready"),
    batch(28, "ready", { source_type: "ax", original_filename: "ax.xlsx" })]} />);
  expect(screen.getByRole("row", { name: /invoice-31\.xlsx 3DT invoice Kenya Confirmed/ })).toBeTruthy();
  expect(screen.getByRole("row", { name: /invoice-30\.xlsx 3DT invoice Brinks \(removed\) Confirmed/ })).toBeTruthy();
  expect(screen.getByRole("row", { name: /invoice-29\.xlsx 3DT invoice No distributor Confirmed/ })).toBeTruthy();
  expect(screen.getByRole("row", { name: /ax\.xlsx AX agreements – Confirmed/ })).toBeTruthy();
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("the distributor of a loaded file can be changed, but not of an AX file", async () => {
  const api = fakeApi({ "PUT /api/v1/imports/31/distributor": { status: 200, body: batch(31, "ready", { distributor_id: 1 }) } });
  const onDistributor = vi.fn();
  render(<History canDownload={false} onReview={vi.fn()} distributors={DISTRIBUTORS} onDistributor={onDistributor} batches={[
    batch(31, "ready", { distributor_id: 2 }), batch(28, "ready", { source_type: "ax", original_filename: "ax.xlsx" })]} />);
  expect(screen.queryByLabelText("Distributor of ax.xlsx")).toBeNull();
  const choice = screen.getByLabelText<HTMLSelectElement>("Distributor of invoice-31.xlsx");
  expect([...choice.options].map((o) => o.textContent)).toEqual(["No distributor", "Kenya", "Brinks (removed)"]);
  expect(choice.value).toBe("2");
  expect(screen.getByText("A change of distributor counts from the next run of the month.")).toBeTruthy();

  fireEvent.change(choice, { target: { value: "1" } });
  await vi.waitFor(() => expect(onDistributor).toHaveBeenCalledOnce());
  expect(api.calls[0]).toMatchObject({ method: "PUT", path: "/api/v1/imports/31/distributor", body: { distributor_id: 1 } });
  expect(choice.value).toBe("1");

  fireEvent.change(choice, { target: { value: "" } });
  await vi.waitFor(() => expect(api.calls[1]?.body).toEqual({ distributor_id: null }));
});

test("a refused change shows the reason and the file's own distributor again", async () => {
  fakeApi({ "PUT /api/v1/imports/31/distributor": { status: 409, body: { title: "The period is locked", status: 409 } } });
  const onDistributor = vi.fn();
  render(<History canDownload={false} onReview={vi.fn()} distributors={DISTRIBUTORS} onDistributor={onDistributor} batches={[batch(31, "ready")]} />);
  const choice = screen.getByLabelText<HTMLSelectElement>("Distributor of invoice-31.xlsx");
  fireEvent.change(choice, { target: { value: "1" } });
  expect((await screen.findByRole("alert")).textContent).toBe("The period is locked");
  expect(choice.value).toBe("");
  expect(onDistributor).toHaveBeenCalledOnce(); // the month may have been locked meanwhile
});
