import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { BatchStage } from "./BatchStage";
import { useBatch } from "./useBatch";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const batch = (status: string, extra: Record<string, unknown> = {}) => ({
  id: 31, period: "2026-11", status, source_type: status === "uploaded" ? null : "ax", original_filename: "ax.csv",
  size_bytes: 10, sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null,
  snapshot_at: null, row_count: null, rejected_count: null, uploaded_by: 1, uploaded_at: "2026-12-01T08:00:00Z",
  confirmed_by: null, confirmed_at: null, superseded_by: null, column_match: null, ...extra,
});

/** Answers GET /imports/31 with the next status each time; the last one repeats. */
function statuses(...list: string[]) {
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const path = new URL(input.url).pathname;
    asked.push(path);
    const json = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
    if (path === "/api/v1/imports/31/issues") {
      return json(200, { items: [{ id: 1, severity: "error", code: "ax_entity_required",
        message: "ax.csv: an AX CSV needs its business line chosen at upload (41, 49)", sheet: null, row: null, column: null }],
      next_cursor: null });
    }
    const status = list.length > 1 ? list.shift()! : list[0]!;
    return status === "gone" ? json(404, { title: "Import not found", status: 404 }) : json(200, batch(status));
  });
  return asked;
}

function Probe({ id }: { id: number | null }) {
  const { batch: b, issues, error } = useBatch(id, 10);
  return <BatchStage batch={b} issues={issues} error={error} />;
}

test("each stage is shown in words until the file is ready for review, then asking stops", async () => {
  const asked = statuses("uploaded", "validating", "needs_review");
  render(<Probe id={31} />);
  expect(await screen.findByText("Ready for review")).toBeTruthy();
  expect(screen.getByText("AX agreements")).toBeTruthy();
  const settled = asked.length;
  await new Promise((r) => setTimeout(r, 50));
  expect(asked.length).toBe(settled);
});

test("the stages before review are shown as they come", async () => {
  statuses("uploaded", "uploaded", "validating", "validating", "validating", "needs_review");
  render(<Probe id={31} />);
  expect(await screen.findByText("Waiting to be read")).toBeTruthy();
  expect(await screen.findByText("Being checked")).toBeTruthy();
  expect(await screen.findByText("Ready for review")).toBeTruthy();
});

test("leaving before the file settles stops the asking", async () => {
  const asked = statuses("validating");
  const { unmount } = render(<Probe id={31} />);
  await waitFor(() => expect(asked.length).toBeGreaterThan(1));
  unmount();
  const atUnmount = asked.length;
  await new Promise((r) => setTimeout(r, 50));
  expect(asked.length).toBe(atUnmount);
});

test("a failed file says so and shows its issues, a missing business line included", async () => {
  statuses("validating", "failed");
  render(<Probe id={31} />);
  expect(await screen.findByText("Failed")).toBeTruthy();
  expect(await screen.findByText("ax.csv: an AX CSV needs its business line chosen at upload (41, 49)")).toBeTruthy();
});

test("an import that no longer exists says so", async () => {
  statuses("gone");
  render(<Probe id={31} />);
  expect(await screen.findByText("This import no longer exists")).toBeTruthy();
});

test("no id asks nothing", async () => {
  const asked = statuses("validating");
  render(<Probe id={null} />);
  await new Promise((r) => setTimeout(r, 30));
  expect(asked).toEqual([]);
});

test("an ended session stops the asking and says to sign in again", async () => {
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    asked.push(new URL(input.url).pathname);
    return new Response(JSON.stringify({ title: "Not signed in", status: 401 }), { status: 401, headers: { "content-type": "application/json" } });
  });
  render(<Probe id={31} />);
  expect(await screen.findByText("Your session has ended. Sign in again.")).toBeTruthy();
  await new Promise((r) => setTimeout(r, 50));
  expect(asked.length).toBe(1);
});

test("a server error is asked again", async () => {
  let calls = 0;
  vi.stubGlobal("fetch", async () => {
    calls += 1;
    return calls === 1
      ? new Response(null, { status: 503 })
      : new Response(JSON.stringify(batch("needs_review")), { status: 200, headers: { "content-type": "application/json" } });
  });
  render(<Probe id={31} />);
  expect(await screen.findByText("Ready for review")).toBeTruthy();
});
