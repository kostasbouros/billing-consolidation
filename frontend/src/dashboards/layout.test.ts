import { verticalCompactor } from "react-grid-layout/core";
import { expect, test } from "vitest";
import type { Widget } from "./api";
import { add, move, ordered, pack, remove, resize } from "./layout";

const at = (id: string, x: number, y: number, w = 2, h = 2): Widget => ({ id, type: "kpi_card", version: 1, config: { kpi: "devices" }, x, y, w, h });
const A = at("a", 0, 0);
const B = at("b", 4, 0, 4, 3);
const C = at("c", 0, 3, 12, 2);

test("ordered reads top to bottom, then left to right", () => {
  expect(ordered([C, B, A]).map((w) => w.id)).toEqual(["a", "b", "c"]);
});

test("move shifts a widget sideways and keeps it on the 12-column grid", () => {
  expect(move([A, B], "b", 2, 0).find((w) => w.id === "b")).toMatchObject({ x: 6, y: 0 });
  // 4 wide at x 4: the right-most place is 12 − 4 = 8.
  expect(move([B], "b", 10, 0)[0]).toMatchObject({ x: 8 });
  expect(move([A], "a", -1, -1)[0]).toMatchObject({ x: 0, y: 0 });
});

test("resize grows and shrinks a widget within the grid, never below 1", () => {
  expect(resize([B], "b", 2, 1)[0]).toMatchObject({ w: 6, h: 4 });
  // At x 4 the widest is 12 − 4 = 8.
  expect(resize([B], "b", 9, 0)[0]).toMatchObject({ w: 8 });
  expect(resize([A], "a", -5, -5)[0]).toMatchObject({ w: 1, h: 1 });
});

test("add puts a new widget at the bottom with a fresh id and leaves the others alone", () => {
  const out = add([A, B, C], "outcome_bar", 1);
  expect(out.slice(0, 3)).toEqual([A, B, C]);
  // C ends at y 3 + 2 = 5, the lowest edge.
  expect(out[3]).toMatchObject({ type: "outcome_bar", version: 1, config: {}, x: 0, y: 5, w: 6, h: 4 });
  expect([A, B, C].map((w) => w.id)).not.toContain(out[3]!.id);
  expect(add(out, "outcome_bar", 1)[4]!.id).not.toBe(out[3]!.id);
});

test("a new KPI card starts small and with a KPI chosen", () => {
  expect(add([], "kpi_card", 1)[0]).toMatchObject({ config: { kpi: "devices" }, x: 0, y: 0, w: 2, h: 2 });
});

test("remove takes out only that widget", () => {
  expect(remove([A, B, C], "b").map((w) => w.id)).toEqual(["a", "c"]);
});

/** The order the grid draws after its own vertical packing (react-grid-layout compacts upwards). */
function drawn(widgets: Widget[]): string[] {
  const packed = verticalCompactor.compact(widgets.map((w) => ({ i: w.id, x: w.x, y: w.y, w: w.w, h: w.h })), 12);
  return [...packed].sort((a, b) => a.y - b.y || a.x - b.x).map((l) => l.i);
}

test("moving down swaps a widget with the one under it, so the grid shows the new order", () => {
  const top = at("top", 0, 0, 6, 2);
  const under = at("under", 0, 2, 6, 3);
  const moved = move([top, under], "top", 0, 1);
  expect(drawn(moved)).toEqual(["under", "top"]);
  // No invisible gaps are saved: each takes the other's place.
  expect(moved.map((w) => [w.id, w.y])).toEqual([["top", 3], ["under", 0]]);
});

test("moving up swaps a widget with the one above it", () => {
  const top = at("top", 0, 0, 6, 2);
  const under = at("under", 0, 2, 6, 3);
  expect(drawn(move([top, under], "under", 0, -1))).toEqual(["under", "top"]);
});

test("only a widget that shares columns counts as above or below", () => {
  const left = at("left", 0, 0, 4, 2);
  const right = at("right", 6, 0, 4, 2);
  const under = at("under", 0, 2, 4, 2);
  expect(drawn(move([left, right, under], "under", 0, -1))).toEqual(["under", "right", "left"]);
});

test("nothing above or below: up and down change nothing", () => {
  expect(move([A], "a", 0, -1)).toEqual([A]);
  expect(move([A], "a", 0, 1)).toEqual([A]);
});

test("a card moved down past a wide widget leaves the other cards of its row where they are", () => {
  const at = (id: string, x: number, y: number, w: number, h: number): Widget => ({ id, type: "kpi_card", version: 1, config: {}, x, y, w, h });
  const row = [at("a", 0, 0, 2, 2), at("b", 2, 0, 2, 2), at("bar", 0, 2, 12, 4)];
  expect(move(row, "b", 0, 1).map((w) => [w.id, w.y])).toEqual([["a", 0], ["b", 6], ["bar", 2]]);
});

test("pack closes gaps and moves overlapping widgets apart, and keeps the list's order", () => {
  expect(pack([at("low", 0, 5, 2, 2), at("grown", 4, 0, 2, 4), at("under", 4, 2, 2, 2)]).map((w) => [w.id, w.y]))
    .toEqual([["low", 0], ["grown", 0], ["under", 4]]);
});
