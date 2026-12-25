import { useCallback, useMemo, useState } from "react";
import { sortRows, type Column, type Dir } from "./table";

export type Sort = { key: string; dir: Dir } | null;
export type Sorting = { sort: Sort; sortBy: (key: string) => void };

/** The rows in the order of the header chosen last; none chosen: as given. Choosing a header again
 * reverses it. Until `ready`, the rows keep their order: a list still loading would jump about. */
export function useSort<T>(rows: T[], columns: Column<T>[], ready = true): Sorting & { shown: T[] } {
  const [sort, setSort] = useState<Sort>(null);
  const shown = useMemo(() => {
    const col = ready && sort && columns.find((c) => c.key === sort.key);
    return col ? sortRows(rows, col, sort.dir) : rows;
  }, [rows, columns, sort, ready]);
  const sortBy = useCallback((key: string) => {
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }, []);
  return { shown, sort, sortBy };
}

/** The aria-sort of a column's header, which also draws its arrow. */
export function ariaSort(sort: Sort, key: string): "ascending" | "descending" | undefined {
  return sort?.key === key ? (sort.dir === "asc" ? "ascending" : "descending") : undefined;
}

/** A table's header cells, one per column, each a button that sorts by it. */
export function SortHeads<T>({ columns, sort, sortBy }: Sorting & { columns: Column<T>[] }) {
  return (
    <>
      {columns.map((c) => (
        <th key={c.key} scope="col" className={c.numeric ? "num" : undefined} aria-sort={ariaSort(sort, c.key)}>
          <button type="button" className="sort" onClick={() => sortBy(c.key)}>{c.label}</button>
        </th>
      ))}
    </>
  );
}
