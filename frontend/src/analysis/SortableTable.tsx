import { useEffect, useMemo, useRef, useState } from "react";
import { useRowKeys } from "./keys";
import { TableBox } from "./TableBox";
import { sortRows, type Column, type Dir } from "./table";

/** A zero is drawn muted, so the numbers that matter stand out in a wide table. */
function cellClass<T>(c: Column<T>, row: T): string | undefined {
  return c.numeric ? (c.value(row) === 0 ? "num zero" : "num") : undefined;
}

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

  const body = useRef<HTMLTableSectionElement>(null);
  // The selected row takes the focus, so Enter opens it and a drawer gives focus back to it.
  useEffect(() => {
    if (selected >= 0) body.current?.querySelector<HTMLElement>(`[data-row="${selected}"]`)?.focus();
  }, [selected]);

  useRowKeys(keyboard ? shown.length : 0, selected, setSelected, (i) => {
    const row = shown[i];
    if (row && onOpen) onOpen(row);
  });

  function sortBy(key: string) {
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }

  return (
    <TableBox label={caption} tall>
    <table className="grid">
      <caption className="sr-only">{caption}</caption>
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
      <tbody ref={body}>
        {shown.map((row, i) => (
          <tr key={rowKey(row)} data-row={i} tabIndex={-1} aria-selected={i === selected ? true : undefined}
            className={onOpen ? "openable" : undefined}
            onClick={onOpen ? () => { setSelected(i); onOpen(row); } : undefined}>
            {columns.map((c, at) => {
              const shownValue = (c.text ? c.text(row) : c.value(row)) ?? "";
              return (
                <td key={c.key} className={cellClass(c, row)}>
                  {/* The first cell is a button, so Tab reaches the row; its click is the row's own. */}
                  {onOpen && at === 0 ? <button type="button" className="link cell">{shownValue}</button> : shownValue}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
    </TableBox>
  );
}
