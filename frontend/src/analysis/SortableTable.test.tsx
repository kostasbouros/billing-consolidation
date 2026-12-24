import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { SortableTable } from "./SortableTable";
import type { Column } from "./table";

afterEach(cleanup);

type R = { name: string; devices: number };
const COLS: Column<R>[] = [
  { key: "name", label: "Name", value: (r) => r.name },
  { key: "devices", label: "Devices", value: (r) => r.devices, numeric: true },
];
const ROWS = [{ name: "b", devices: 5 }, { name: "a", devices: 20 }, { name: "c", devices: 1 }];

function names() {
  return screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
}

test("a header sorts, and a second click reverses", () => {
  render(<SortableTable columns={COLS} rows={ROWS} rowKey={(r) => r.name} caption="Products" />);
  const devices = screen.getByRole("button", { name: "Devices" });
  fireEvent.click(devices);
  expect(names()).toEqual(["c", "b", "a"]);
  expect(screen.getByRole("columnheader", { name: "Devices" }).getAttribute("aria-sort")).toBe("ascending");
  fireEvent.click(devices);
  expect(names()).toEqual(["a", "b", "c"]);
  expect(screen.getByRole("columnheader", { name: "Devices" }).getAttribute("aria-sort")).toBe("descending");
});

test("j selects the next row in the order shown, Enter and a click open a row", () => {
  const onOpen = vi.fn();
  render(<SortableTable columns={COLS} rows={ROWS} rowKey={(r) => r.name} caption="P" keyboard onOpen={onOpen} />);
  fireEvent.click(screen.getByRole("button", { name: "Name" }));
  fireEvent.keyDown(document.body, { key: "j" });
  expect(screen.getAllByRole("row")[1]!.getAttribute("aria-selected")).toBe("true");
  fireEvent.keyDown(document.body, { key: "j" });
  expect(screen.getAllByRole("row")[2]!.getAttribute("aria-selected")).toBe("true");
  fireEvent.keyDown(document.body, { key: "Enter" });
  expect(onOpen).toHaveBeenLastCalledWith(ROWS[0]);
  fireEvent.click(screen.getByText("c"));
  expect(onOpen).toHaveBeenLastCalledWith(ROWS[2]);
});

test("after sorting with a header, j moves focus to the row and Enter opens it without flipping the sort", () => {
  const onOpen = vi.fn();
  render(<SortableTable columns={COLS} rows={ROWS} rowKey={(r) => r.name} caption="P" keyboard onOpen={onOpen} />);
  const header = screen.getByRole("button", { name: "Name" });
  header.focus();
  fireEvent.click(header);
  fireEvent.keyDown(document.activeElement!, { key: "j" });
  const first = screen.getAllByRole("row")[1]!;
  expect(document.activeElement).toBe(first);
  fireEvent.keyDown(document.activeElement!, { key: "Enter" });
  expect(onOpen).toHaveBeenCalledWith(ROWS[1]);
  expect(names()).toEqual(["a", "b", "c"]);
});

test("a row that opens has a button in its first cell; its click opens the row once", () => {
  const onOpen = vi.fn();
  render(<SortableTable columns={COLS} rows={ROWS} rowKey={(r) => r.name} caption="Products" onOpen={onOpen} />);
  fireEvent.click(screen.getByRole("button", { name: "a" }));
  expect(onOpen).toHaveBeenCalledTimes(1);
  expect(onOpen).toHaveBeenCalledWith(ROWS[1]);
});

test("a zero is marked, and a column's text is shown while its value sorts", () => {
  const cols: Column<R>[] = [{ ...COLS[0]!, text: (r) => `<${r.name}>` }, COLS[1]!];
  render(<SortableTable columns={cols} rows={[{ name: "a", devices: 0 }]} rowKey={(r) => r.name} caption="Products" />);
  expect(screen.getByRole("cell", { name: "0" }).className).toContain("zero");
  expect(screen.getByRole("cell", { name: "<a>" })).toBeTruthy();
});
