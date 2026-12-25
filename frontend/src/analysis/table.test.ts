import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { filterRows, loadAll, sortRows, useLoadAll, type Column, type PageAnswer } from "./table";

type R = { n: number | null; s: string };
const N: Column<R> = { key: "n", label: "N", value: (r) => r.n, numeric: true };
const S: Column<R> = { key: "s", label: "S", value: (r) => r.s };
const rows = (ns: (number | null)[]) => ns.map((n) => ({ n, s: "" }));

describe("sortRows", () => {
  test("numbers sort as numbers and nulls go last both ways", () => {
    expect(sortRows(rows([10, 2, null]), N, "asc").map((r) => r.n)).toEqual([2, 10, null]);
    expect(sortRows(rows([10, null, 2]), N, "desc").map((r) => r.n)).toEqual([10, 2, null]);
  });

  test("text sorts with the Greek collator, Greek before Latin", () => {
    const r = ["Ωμέγα", "άλφα", "Beta"].map((s) => ({ n: 0, s }));
    expect(sortRows(r, S, "asc").map((x) => x.s)).toEqual(["άλφα", "Ωμέγα", "Beta"]);
  });

  test("equal values keep their order", () => {
    const r = [{ n: 1, s: "a" }, { n: 1, s: "b" }, { n: 0, s: "c" }];
    expect(sortRows(r, N, "desc").map((x) => x.s)).toEqual(["a", "b", "c"]);
  });
});

describe("filterRows", () => {
  test("ignores case and accents", () => {
    const r = [{ n: 0, s: "Άλφα ΑΕ" }, { n: 0, s: "Beta" }];
    expect(filterRows(r, [S], "αλφα").map((x) => x.s)).toEqual(["Άλφα ΑΕ"]);
  });

  test("empty text keeps every row", () => {
    expect(filterRows(rows([1, 2]), [N], "  ")).toHaveLength(2);
  });
});

function pages(map: Record<string, PageAnswer<number>>) {
  const asked: (string | undefined)[] = [];
  const page = async (cursor: string | undefined) => {
    asked.push(cursor);
    return map[cursor ?? ""]!;
  };
  return { asked, page };
}

describe("loadAll", () => {
  test("follows the cursor to the last page", async () => {
    const { asked, page } = pages({
      "": { items: [1, 2], next_cursor: "a" },
      a: { items: [3], next_cursor: "b" },
      b: { items: [4], next_cursor: null },
    });
    expect(await loadAll(page, new AbortController().signal)).toEqual([1, 2, 3, 4]);
    expect(asked).toEqual([undefined, "a", "b"]);
  });

  test("a failed page gives its status", async () => {
    const { page } = pages({ "": { items: [1], next_cursor: "a" }, a: { failed: true, status: 500 } });
    expect(await loadAll(page, new AbortController().signal)).toEqual({ failed: true, status: 500 });
  });

  test("an aborted load asks for no further page", async () => {
    const ctl = new AbortController();
    const { asked, page } = pages({ "": { items: [1], next_cursor: "a" }, a: { items: [2], next_cursor: null } });
    const run = loadAll(async (c) => { const p = await page(c); ctl.abort(); return p; }, ctl.signal);
    await run;
    expect(asked).toEqual([undefined]);
  });
});

describe("useLoadAll", () => {
  test("no key means no run", () => {
    const { result } = renderHook(() => useLoadAll<number>(null, async () => ({ items: [], next_cursor: null })));
    expect(result.current.status).toBe("noRun");
  });

  test("409 means the run has no results", async () => {
    const { result } = renderHook(() => useLoadAll<number>("1", async () => ({ failed: true, status: 409 })));
    await waitFor(() => expect(result.current.status).toBe("noResults"));
  });

  test("other failures are errors", async () => {
    const { result } = renderHook(() => useLoadAll<number>("1", async () => ({ failed: true, status: 500 })));
    await waitFor(() => expect(result.current.status).toBe("error"));
  });

  test("a changed key drops the old key's late pages", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => (release = r));
    const page = (key: string) => async (cursor: string | undefined): Promise<PageAnswer<string>> => {
      if (key === "1" && cursor === "a") await gate;
      if (key === "1") return cursor ? { items: ["old2"], next_cursor: null } : { items: ["old1"], next_cursor: "a" };
      return { items: ["new"], next_cursor: null };
    };
    const { result, rerender } = renderHook(({ k }) => useLoadAll<string>(k, page(k)), { initialProps: { k: "1" } });
    rerender({ k: "2" });
    await waitFor(() => expect(result.current.rows).toEqual(["new"]));
    release();
    await new Promise((r) => setTimeout(r, 0));
    expect(result.current.rows).toEqual(["new"]);
  });
});

test("a device ID is found with spaces in it; other columns keep their spaces", () => {
  const ID: Column<R> = { ...S, id: true };
  const r = [{ n: 0, s: "350000000000017" }, { n: 0, s: "350000000000025" }];
  expect(filterRows(r, [ID], "35 000000 000001 7").map((x) => x.s)).toEqual(["350000000000017"]);
  expect(filterRows([{ n: 0, s: "ACMEFLEET" }], [S], "acme fleet")).toEqual([]);
});
