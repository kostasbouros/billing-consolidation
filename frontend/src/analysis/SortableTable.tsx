import { useMemo, useState } from "react";
import { useRowKeys } from "./keys";
import { sortRows, type Column, type Dir } from "./table";

type Props<T> = {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  caption: string;
  /** j/k move the selection and Enter opens it. One table per screen should have this. */
  keyboard?: boolean;
  onOpen?: (row: T) => void;
};

/** A table whose headers sort it; the selected row follows the order shown. */
export function SortableTable<T>({ columns, rows, rowKey, caption, keyboard, onOpen }: Props<T>) {
  const [sort, setSort] = useState<{ key: string; dir: Dir } | null>(null);
  const [selected, setSelected] = useState(-1);
  const shown = useMemo(() => {
    const col = sort && columns.find((c) => c.key === sort.key);
    return col ? sortRows(rows, col, sort.dir) : rows;
  }, [rows, columns, sort]);

  useRowKeys(keyboard ? shown.length : 0, selected, setSelected, (i) => {
    const row = shown[i];
    if (row && onOpen) onOpen(row);
  });

  function sortBy(key: string) {
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }

  return (
    <table className="grid">
      <caption className="visually-hidden">{caption}</caption>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c.key} scope="col" className={c.numeric ? "num" : undefined}
              aria-sort={sort?.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : undefined}>
              <button type="button" className="sort" onClick={() => sortBy(c.key)}>{c.label}</button>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {shown.map((row, i) => (
          <tr key={rowKey(row)} aria-selected={i === selected ? true : undefined}
            className={onOpen ? "openable" : undefined}
            onClick={onOpen ? () => { setSelected(i); onOpen(row); } : undefined}>
            {columns.map((c) => <td key={c.key} className={c.numeric ? "num" : undefined}>{c.value(row) ?? ""}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
