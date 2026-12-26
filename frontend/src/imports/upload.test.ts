// @vitest-environment node
// Node's own File and FormData: jsdom's can't be put in a fetch Request under Vitest.
import { afterEach, expect, test, vi } from "vitest";
import { uploadOne } from "./upload";

// The client takes its base URL from the page's address when it loads; Node has none.
vi.hoisted(() => {
  Object.assign(globalThis, { location: { origin: "http://localhost:5173" } });
});

type Seen = { url: string; key: string | null; fields: [string, string][] };

function serve(status: number, body: unknown): Seen[] {
  const seen: Seen[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const form = await input.formData();
    seen.push({
      url: new URL(input.url).pathname,
      key: input.headers.get("Idempotency-Key"),
      fields: [...form.entries()].map(([k, v]) => [k, typeof v === "string" ? v : (v as File).name]),
    });
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  });
  return seen;
}

afterEach(() => vi.unstubAllGlobals());

test("one file goes as multipart with its month, business line and key", async () => {
  const seen = serve(202, { batches: [{ batch_id: 31, job_id: 90, file_name: "ax.csv" }] });
  const result = await uploadOne(new File(["a;b"], "ax.csv"), "2026-11", "49", "key-1");
  expect(result).toEqual({ ok: true, batchId: 31 });
  expect(seen).toEqual([{ url: "/api/v1/imports", key: "key-1",
    fields: [["files", "ax.csv"], ["period", "2026-11"], ["ax_entity", "49"]] }]);
});

test("a file that is not AX sends no business line", async () => {
  const seen = serve(202, { batches: [{ batch_id: 32, job_id: 91, file_name: "invoice.xlsx" }] });
  await uploadOne(new File(["x"], "invoice.xlsx"), "2026-11", null, "key-2");
  expect(seen[0]?.fields).toEqual([["files", "invoice.xlsx"], ["period", "2026-11"]]);
});

test("a chosen distributor goes with the file", async () => {
  const seen = serve(202, { batches: [{ batch_id: 33, job_id: 92, file_name: "invoice.xlsx" }] });
  await uploadOne(new File(["x"], "invoice.xlsx"), "2026-11", null, "key-3", 7);
  expect(seen[0]?.fields).toEqual([["files", "invoice.xlsx"], ["period", "2026-11"], ["distributor_id", "7"]]);
});

test("a refused file gives the server's reason", async () => {
  serve(409, { title: "invoice.xlsx was already imported", status: 409, batch_id: 7 });
  expect(await uploadOne(new File(["x"], "invoice.xlsx"), "2026-11", null, "k"))
    .toEqual({ ok: false, message: "invoice.xlsx was already imported" });
});

test("an unreachable API says so", async () => {
  vi.stubGlobal("fetch", async () => { throw new TypeError("offline"); });
  expect(await uploadOne(new File(["x"], "a.csv"), "2026-11", null, "k"))
    .toEqual({ ok: false, message: null });
});
