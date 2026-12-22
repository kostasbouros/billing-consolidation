import { expect, test } from "vitest";
import type { Widget } from "./api";
import { add, move, ordered, remove, resize } from "./layout";

const at = (id: string, x: number, y: number, w = 2, h = 2): Widget => ({ id, type: "kpi_card", version: 1, config: { kpi: "devices" }, x, y, w, h });
const A = at("a", 0, 0);
const B = at("b", 4, 0, 4, 3);
const C = at("c", 0, 3, 12, 2);

test("ordered reads top to bottom, then left to right", () => {
  expect(ordered([C, B, A]).map((w) => w.id)).toEqual(["a", "b", "c"]);
});

test("move shifts a widget and keeps it on the 12-column grid", () => {
  expect(move([A, B], "b", 2, 1).find((w) => w.id === "b")).toMatchObject({ x: 6, y: 1 });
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
