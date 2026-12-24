import { act, renderHook } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Widget } from "./api";
import { useDraft } from "./draft";
import { duplicate, place } from "./layout";

const at = (id: string, x: number, y: number, w: number, h: number): Widget => ({ id, type: "kpi_card", version: 1, config: { kpi: "devices" }, x, y, w, h });
const A = at("a", 0, 0, 2, 2);
const ids = (w: Widget[] | null) => w?.map((x) => x.id);

test("undo and redo go through the changes; a new change drops what was undone", () => {
  const { result } = renderHook(() => useDraft());
  act(() => result.current.start([A]));
  expect([result.current.canUndo, result.current.canRedo]).toEqual([false, false]);
  act(() => result.current.change((d) => [...d, at("b", 2, 0, 2, 2)]));
  act(() => result.current.change((d) => [...d, at("c", 4, 0, 2, 2)]));
  act(() => result.current.undo());
  expect(ids(result.current.widgets)).toEqual(["a", "b"]);
  act(() => result.current.redo());
  expect(ids(result.current.widgets)).toEqual(["a", "b", "c"]);
  act(() => result.current.undo());
  act(() => result.current.change((d) => d.slice(1)));
  expect(ids(result.current.widgets)).toEqual(["b"]);
  expect(result.current.canRedo).toBe(false);
});

test("typing in one box is one step, a change of nothing is none, and 50 steps are kept", () => {
  const { result } = renderHook(() => useDraft());
  act(() => result.current.start([A]));
  act(() => result.current.change((d) => d.map((w) => ({ ...w })))); // the same places and settings
  expect(result.current.canUndo).toBe(false);
  for (const title of ["M", "My", "My "]) act(() => result.current.change((d) => d.map((w) => ({ ...w, config: { title } })), "a:title"));
  act(() => result.current.undo());
  expect(result.current.widgets).toEqual([A]);
  for (let i = 1; i <= 60; i += 1) act(() => result.current.change((d) => d.map((w) => ({ ...w, y: i }))));
  for (let i = 0; i < 60; i += 1) act(() => result.current.undo());
  expect(result.current.widgets![0]!.y).toBe(10);
});

test("a new widget goes in the first free space it fits, a copy keeps the settings", () => {
  const board = [at("a", 0, 0, 6, 2), at("b", 0, 2, 12, 3)];
  const start = { type: "measure", version: 1, config: { measure: "unexplained" }, h: 2 };
  expect(place(board, { ...start, w: 6 })[2]).toMatchObject({ id: "measure-3", x: 6, y: 0 });
  expect(place(board, { ...start, w: 7 })[2]).toMatchObject({ x: 0, y: 5 });
  expect(duplicate(board, "a")[2]).toEqual({ ...board[0], id: "kpi_card-3", x: 6, y: 0 });
});
