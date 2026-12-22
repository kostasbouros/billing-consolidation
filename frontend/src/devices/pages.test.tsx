import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { useDevicePages } from "./pages";
import { device } from "./testing";

afterEach(() => vi.unstubAllGlobals());

/** A fetch that answers device pages: page "" then "p2" (last), each with one device named by the query. */
function devicesApi(opts: { hold?: (url: URL) => Promise<void> | undefined; status?: number } = {}) {
  const asked: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    asked.push(url.searchParams);
    await opts.hold?.(url);
    if (opts.status) return new Response(null, { status: opts.status });
    const cursor = url.searchParams.get("cursor");
    const tag = `${url.searchParams.get("outcome") ?? "any"}-${cursor ?? "p1"}`;
    return new Response(JSON.stringify({ items: [device(tag)], next_cursor: cursor ? null : "p2" }),
      { status: 200, headers: { "content-type": "application/json" } });
  });
  return asked;
}

test("every filter in the address reaches the request", async () => {
  const asked = devicesApi();
  const filters = { customer: "C1", company: "Acme", product: "Pro", service: "Fleet", region: "greece",
    business_line: "41", unit_status: "Active", outcome: "unexplained" };
  renderHook(() => useDevicePages(12, filters));
  await waitFor(() => expect(asked).toHaveLength(1));
  for (const [k, v] of Object.entries(filters)) expect(asked[0]!.get(k)).toBe(v);
  expect(asked[0]!.get("limit")).toBe("200");
});

test("more asks for the next page with its cursor, once, and stops at the end", async () => {
  const asked = devicesApi();
  const { result } = renderHook(() => useDevicePages(12, {}));
  await waitFor(() => expect(result.current.rows).toHaveLength(1));
  act(() => { result.current.more(); result.current.more(); });
  await waitFor(() => expect(result.current.rows.map((r) => r.device_key)).toEqual(["any-p1", "any-p2"]));
  expect(asked.map((q) => q.get("cursor"))).toEqual([null, "p2"]);
  expect(result.current.done).toBe(true);
  act(() => result.current.more());
  expect(asked).toHaveLength(2);
});

test("changed filters start again and drop pages for the old ones", async () => {
  let release!: () => void;
  const gate = new Promise<void>((r) => (release = r));
  devicesApi({ hold: (url) => (url.searchParams.get("cursor") === "p2" && !url.searchParams.get("outcome") ? gate : undefined) });
  const { result, rerender } = renderHook(({ f }) => useDevicePages(12, f), { initialProps: { f: {} as Record<string, string> } });
  await waitFor(() => expect(result.current.rows).toHaveLength(1));
  act(() => result.current.more());
  rerender({ f: { outcome: "ax_only" } });
  await waitFor(() => expect(result.current.rows.map((r) => r.device_key)).toEqual(["ax_only-p1"]));
  release();
  await new Promise((r) => setTimeout(r, 0));
  expect(result.current.rows.map((r) => r.device_key)).toEqual(["ax_only-p1"]);
});

test("no run, and a run without results", async () => {
  devicesApi({ status: 409 });
  expect(renderHook(() => useDevicePages(undefined, {})).result.current.status).toBe("noRun");
  const { result } = renderHook(() => useDevicePages(12, {}));
  await waitFor(() => expect(result.current.status).toBe("noResults"));
});

test("a failed page is an error", async () => {
  devicesApi({ status: 500 });
  const { result } = renderHook(() => useDevicePages(12, {}));
  await waitFor(() => expect(result.current.status).toBe("error"));
});
