import { verticalCompactor } from "react-grid-layout/core";
import type { Widget } from "./api";

/** The dashboard grid has 12 columns; rows grow downwards without limit. */
export const COLS = 12;

const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

/** Reading order: top to bottom, then left to right. */
export function ordered(widgets: Widget[]): Widget[] {
  return [...widgets].sort((a, b) => a.y - b.y || a.x - b.x);
}

function change(widgets: Widget[], id: string, f: (w: Widget) => Widget): Widget[] {
  return widgets.map((w) => (w.id === id ? f(w) : w));
}

const sharesColumns = (a: Widget, b: Widget) => a.x < b.x + b.w && b.x < a.x + a.w;

/** Sideways by `dx` columns; up or down (`dy` < 0 or > 0) by swapping places with the nearest
 * widget above or below that shares a column. The grid packs widgets upwards, so a one-row step
 * would be drawn back where it was; a swap is what the reader sees as "moved down". */
export function move(widgets: Widget[], id: string, dx: number, dy: number): Widget[] {
  let out = dx ? change(widgets, id, (w) => ({ ...w, x: clamp(w.x + dx, 0, COLS - w.w) })) : widgets;
  const me = out.find((w) => w.id === id);
  if (!dy || !me) return out;
  const others = out.filter((w) => w.id !== id && sharesColumns(w, me));
  const neighbour = dy > 0
    ? others.filter((w) => w.y > me.y).sort((a, b) => a.y - b.y)[0]
    : others.filter((w) => w.y < me.y).sort((a, b) => b.y - a.y)[0];
  if (!neighbour) return out;
  // Another widget holds the lower one down: it stays, and only this one goes, to just under it.
  const held = out.some((w) => w.id !== id && w.id !== neighbour.id && sharesColumns(w, neighbour) && w.y < neighbour.y && w.y + w.h > me.y);
  if (dy > 0 && held) return change(out, id, (w) => ({ ...w, y: neighbour.y + neighbour.h }));
  const [upper, lower] = dy > 0 ? [me, neighbour] : [neighbour, me];
  // The lower one moves up to where the upper one was; the upper one goes just under it.
  const places = new Map([[lower.id, upper.y], [upper.id, upper.y + lower.h]]);
  out = out.map((w) => (places.has(w.id) ? { ...w, y: places.get(w.id)! } : w));
  return out;
}

export function resize(widgets: Widget[], id: string, dw: number, dh: number): Widget[] {
  return change(widgets, id, (w) => ({ ...w, w: clamp(w.w + dw, 1, COLS - w.x), h: Math.max(1, w.h + dh) }));
}

/** The places the grid draws: no gaps above a widget and no overlaps. */
export function pack(widgets: Widget[]): Widget[] {
  const packed = verticalCompactor.compact(widgets.map((w) => ({ i: w.id, x: w.x, y: w.y, w: w.w, h: w.h })), COLS);
  const at = new Map(packed.map((l) => [l.i, l.y]));
  return widgets.map((w) => ({ ...w, y: at.get(w.id) ?? w.y }));
}

/** Starting size and settings of a new widget of each type. */
export const START: Record<string, { w: number; h: number; config: Record<string, unknown> }> = {
  kpi_card: { w: 2, h: 2, config: { kpi: "devices" } },
  top_customers_by_gap: { w: 5, h: 5, config: { n: 10 } },
  device_list: { w: 6, h: 5, config: { limit: 20 } },
  connections_by_product: { w: 12, h: 10, config: {} },
  connections_b2b: { w: 6, h: 11, config: {} },
  connections_b2c: { w: 6, h: 11, config: {} },
};

/** A new widget at the bottom, with an id no other widget has. */
export function add(widgets: Widget[], type: string, version: number): Widget[] {
  const start = START[type] ?? { w: 6, h: 4, config: {} };
  const bottom = widgets.reduce((lowest, w) => Math.max(lowest, w.y + w.h), 0);
  return [...widgets, { id: freshId(widgets, type), type, version, config: start.config, x: 0, y: bottom, w: start.w, h: start.h }];
}

function freshId(widgets: Widget[], type: string): string {
  const taken = new Set(widgets.map((w) => w.id));
  let n = widgets.length + 1;
  while (taken.has(`${type}-${n}`)) n += 1;
  return `${type}-${n}`;
}

/** A new widget, last in the list, in the first free space it fits, reading order. */
export function place(widgets: Widget[], start: Pick<Widget, "type" | "version" | "config" | "w" | "h">): Widget[] {
  const free = (x: number, y: number) => !widgets.some((o) =>
    x < o.x + o.w && o.x < x + start.w && y < o.y + o.h && o.y < y + start.h);
  let x = 0;
  let y = 0;
  while (!free(x, y)) {
    x += 1;
    if (x + start.w > COLS) {
      x = 0;
      y += 1;
    }
  }
  return [...widgets, { ...start, id: freshId(widgets, start.type), x, y }];
}

export function duplicate(widgets: Widget[], id: string): Widget[] {
  const from = widgets.find((w) => w.id === id);
  return from ? place(widgets, from) : widgets;
}

export function remove(widgets: Widget[], id: string): Widget[] {
  return widgets.filter((w) => w.id !== id);
}
