import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { StatusStrip } from "./StatusStrip";
import type { Batch } from "./useBatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const MANAGER = { ...ME_ADMIN, permissions: ["imports:read", "runs:read", "runs:create", "runs:publish"] };
const ANALYST = { ...ME_ADMIN, permissions: ["imports:read", "runs:read", "runs:create"] };
const VIEWER = { ...ME_ADMIN, permissions: ["imports:read", "runs:read"] };
const OPEN = { period: "2026-11", status: "open" };

const batch = (id: number, source: string, status = "ready"): Batch => ({
  id, period: "2026-11", status, source_type: source, original_filename: `${source}.xlsx`, size_bytes: 1,
  sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null,
  row_count: 1, rejected_count: 0, uploaded_by: 1, uploaded_at: "2026-12-01T08:00:00Z", confirmed_by: null,
  confirmed_at: null, superseded_by: null, column_match: null,
});
const ALL_READY = [batch(3, "invoice_3dt"), batch(2, "ax"), batch(1, "unit_listing")];

const run = (id: number, status: string) => ({
  id, period: "2026-11", status, published_at: null, ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [],
  created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null, published_by: null,
  engine_version: "1", rule_set_id: null, integrity_ok: true, integrity_failures: null, totals: null,
});

function withRuns(items: unknown[]) {
  return fakeApi({ "GET /api/v1/runs": { status: 200, body: { items, next_cursor: null } } });
}

test("each source shows whether the month has a confirmed file of it", async () => {
  withRuns([]);
  render(<StatusStrip me={VIEWER} month={OPEN} batches={[batch(3, "invoice_3dt"), batch(2, "ax", "needs_review")]} onChanged={vi.fn()} />);
  const sources = await screen.findByRole("list", { name: "Sources of the month" });
  expect(within(sources).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "3DT invoice: Ready", "AX agreements: Missing", "Unit listing: Missing",
  ]);
});

test("starting a run posts the month with a key and follows the run until it finishes", async () => {
  const api = withRuns([]);
  api.replies["POST /api/v1/runs"] = { status: 202, body: { run_id: 12, job_id: 90 } };
  api.replies["GET /api/v1/runs/12"] = { status: 200, body: run(12, "running") };
  render(<StatusStrip me={ANALYST} month={OPEN} batches={ALL_READY} onChanged={vi.fn()} everyMs={10} />);

  fireEvent.click(await screen.findByRole("button", { name: "Start run" }));
  expect(await screen.findByText("Run #12 is running")).toBeTruthy();
  const post = api.calls.find((c) => c.method === "POST")!;
  expect(post.body).toEqual({ period: "2026-11" });
  expect(api.headers.find((h) => h.get("Idempotency-Key"))).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Start run" })).toBeNull();

  api.replies["GET /api/v1/runs/12"] = { status: 200, body: run(12, "succeeded") };
  expect(await screen.findByText("Run #12 finished")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Publish" })).toBeNull(); // no runs:publish
});

test("a run refused for missing sources names them in words", async () => {
  const api = withRuns([]);
  api.replies["POST /api/v1/runs"] = { status: 409, body: {
    title: "No ready import of 2026-11 for: ax, unit_listing", status: 409, missing: ["ax", "unit_listing"] } };
  render(<StatusStrip me={ANALYST} month={OPEN} batches={[batch(3, "invoice_3dt")]} onChanged={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Start run" }));
  expect((await screen.findByRole("alert")).textContent).toBe("A confirmed file is missing for: AX agreements, Unit listing");
});

test("a finished run can be published by someone who may publish", async () => {
  const api = withRuns([run(12, "succeeded")]);
  api.replies["POST /api/v1/runs/12/publish"] = { status: 200, body: run(12, "published") };
  const onChanged = vi.fn();
  render(<StatusStrip me={MANAGER} month={OPEN} batches={ALL_READY} onChanged={onChanged} />);
  fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
  fireEvent.click(within(await screen.findByRole("group", { name: "Publish run #12 for November 2026?" })).getByRole("button", { name: "Publish" }));
  expect(await screen.findByText("Run #12 is published")).toBeTruthy();
  expect(onChanged).toHaveBeenCalled();
});

test("a failed run says so", async () => {
  withRuns([run(12, "failed")]);
  render(<StatusStrip me={MANAGER} month={OPEN} batches={ALL_READY} onChanged={vi.fn()} />);
  expect(await screen.findByText("Run #12 failed")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Start run" })).toBeTruthy();
});

test("without runs:create there is no Start run", async () => {
  withRuns([]);
  render(<StatusStrip me={VIEWER} month={OPEN} batches={ALL_READY} onChanged={vi.fn()} />);
  await screen.findByRole("list", { name: "Sources of the month" });
  expect(screen.queryByRole("button")).toBeNull();
});

test("a locked month says why and offers nothing", async () => {
  withRuns([run(12, "published")]);
  render(<StatusStrip me={MANAGER} month={{ period: "2026-11", status: "locked" }} batches={ALL_READY} onChanged={vi.fn()} />);
  expect(await screen.findByText("This month is locked: files, runs and publishing are refused")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("a month locked meanwhile: the refusal is shown and the screen reloads the month", async () => {
  const api = withRuns([run(12, "succeeded")]);
  api.replies["POST /api/v1/runs/12/publish"] = { status: 409, body: { title: "Period 2026-11 is locked", status: 409 } };
  const onChanged = vi.fn();
  render(<StatusStrip me={MANAGER} month={OPEN} batches={ALL_READY} onChanged={onChanged} />);
  fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
  fireEvent.click(within(await screen.findByRole("group", { name: "Publish run #12 for November 2026?" })).getByRole("button", { name: "Publish" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Period 2026-11 is locked");
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
});

test("Publish asks first, names the run it replaces, and Cancel publishes nothing", async () => {
  const api = withRuns([run(12, "succeeded"), run(9, "published")]);
  render(<StatusStrip me={MANAGER} month={OPEN} batches={ALL_READY} onChanged={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Publish" }));
  const ask = screen.getByRole("group", { name: "Publish run #12 for November 2026?" });
  expect(ask.textContent).toContain("It replaces run #9");
  fireEvent.click(within(ask).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("group")).toBeNull();
  expect(api.calls.filter((c) => c.method === "POST")).toEqual([]);
});

test("the strip counts the invoices in use that have no distributor", async () => {
  withRuns([]);
  const invoices = [batch(3, "invoice_3dt"), batch(4, "invoice_3dt", "needs_review"), batch(5, "invoice_3dt", "failed"),
    { ...batch(6, "invoice_3dt"), distributor_id: 1 }, batch(2, "ax"), batch(1, "unit_listing")];
  const { rerender } = render(<StatusStrip me={VIEWER} month={OPEN} batches={invoices} distributors onChanged={vi.fn()} />);
  expect(await screen.findByText("2 invoices have no distributor. Choose it in the month's files.")).toBeTruthy();
  rerender(<StatusStrip me={VIEWER} month={OPEN} batches={invoices} onChanged={vi.fn()} />);
  expect(screen.queryByText(/no distributor/)).toBeNull(); // the list is empty: nobody uses them
});
