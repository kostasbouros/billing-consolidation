import { useEffect, useState } from "react";

/** One column of an analysis table: its header and how to read a row's value. */
export type Column<T> = {
  key: string;
  label: string;
  value: (row: T) => string | number | null;
  numeric?: boolean;
  /** A device ID: found also when it is typed or pasted with spaces in it. */
  id?: boolean;
  /** What the cell shows, when that is not the value it is sorted by (a date). */
  text?: (row: T) => string;
};

export type Dir = "asc" | "desc";
export type Failure = { failed: true; status: number };
export type Page<T> = { items: T[]; next_cursor: string | null };
export type PageAnswer<T> = Page<T> | Failure;
export type LoadStatus = "loading" | "ready" | "noRun" | "noResults" | "error";

const collator = new Intl.Collator("el", { numeric: true, sensitivity: "base" });

/** Sorted copy: numbers as numbers, text with the Greek collator, blanks last either way. */
export function sortRows<T>(rows: T[], col: Column<T>, dir: Dir): T[] {
  const sign = dir === "asc" ? 1 : -1;
  return rows
    .map((row, i) => ({ row, i, v: col.value(row) }))
    .sort((a, b) => {
      if (a.v === null || a.v === "") return b.v === null || b.v === "" ? a.i - b.i : 1;
      if (b.v === null || b.v === "") return -1;
      const c = typeof a.v === "number" && typeof b.v === "number" ? a.v - b.v : collator.compare(String(a.v), String(b.v));
      return c === 0 ? a.i - b.i : sign * c;
    })
    .map((x) => x.row);
}

/** Lower case without accents, so "αλφα" finds "Άλφα". */
export function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** Whether a device ID contains the text, ignoring spaces and case; empty text finds every ID. */
export function hasId(id: string, text: string): boolean {
  const bare = (s: string) => fold(s).replace(/\s+/g, "");
  return bare(id).includes(bare(text));
}

/** Rows where any column's value contains the text, ignoring case and accents. */
export function filterRows<T>(rows: T[], cols: Column<T>[], text: string): T[] {
  const want = fold(text.trim());
  if (!want) return rows;
  return rows.filter((row) => cols.some((c) => {
    const v = c.text ? c.text(row) : c.value(row);
    return v !== null && (c.id ? hasId(String(v), text) : fold(String(v)).includes(want));
  }));
}

/** Every page of a cursor-paged list, in order; stops when the signal is aborted. */
export async function loadAll<T>(
  page: (cursor: string | undefined) => Promise<PageAnswer<T>>,
  signal: AbortSignal,
): Promise<T[] | Failure> {
  const out: T[] = [];
  let cursor: string | undefined;
  for (;;) {
    const answer = await page(cursor);
    if ("failed" in answer) return answer;
    out.push(...answer.items);
    if (answer.next_cursor === null || signal.aborted) return out;
    cursor = answer.next_cursor;
  }
}

/** Loads every page for a key (a run, with its filters). No key: no run to show. A changed key
 * drops the old key's answers. */
export function useLoadAll<T>(
  key: string | null,
  page: (cursor: string | undefined) => Promise<PageAnswer<T>>,
): { rows: T[] | null; status: LoadStatus } {
  const [state, setState] = useState<{ key: string | null; rows: T[] | null; status: LoadStatus }>(
    { key: null, rows: null, status: "noRun" },
  );

  useEffect(() => {
    if (key === null) return;
    const ctl = new AbortController();
    void loadAll(page, ctl.signal).then((answer) => {
      if (ctl.signal.aborted) return;
      if ("failed" in answer) setState({ key, rows: null, status: answer.status === 409 ? "noResults" : "error" });
      else setState({ key, rows: answer, status: "ready" });
    }, () => { if (!ctl.signal.aborted) setState({ key, rows: null, status: "error" }); });
    return () => ctl.abort();
    // The page function is rebuilt each render; the key names what it loads.
  }, [key]);

  if (key === null) return { rows: null, status: "noRun" };
  if (state.key !== key) return { rows: null, status: "loading" };
  return { rows: state.rows, status: state.status };
}
