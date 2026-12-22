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

export function move(widgets: Widget[], id: string, dx: number, dy: number): Widget[] {
  return change(widgets, id, (w) => ({ ...w, x: clamp(w.x + dx, 0, COLS - w.w), y: Math.max(0, w.y + dy) }));
}

export function resize(widgets: Widget[], id: string, dw: number, dh: number): Widget[] {
  return change(widgets, id, (w) => ({ ...w, w: clamp(w.w + dw, 1, COLS - w.x), h: Math.max(1, w.h + dh) }));
}

/** Starting size and settings of a new widget of each type. */
const START: Record<string, { w: number; h: number; config: Record<string, unknown> }> = {
  kpi_card: { w: 2, h: 2, config: { kpi: "devices" } },
  top_customers_by_gap: { w: 5, h: 5, config: { n: 10 } },
  device_list: { w: 6, h: 5, config: { limit: 20 } },
};

/** A new widget at the bottom, with an id no other widget has. */
export function add(widgets: Widget[], type: string, version: number): Widget[] {
  const start = START[type] ?? { w: 6, h: 4, config: {} };
  const bottom = widgets.reduce((lowest, w) => Math.max(lowest, w.y + w.h), 0);
  const taken = new Set(widgets.map((w) => w.id));
  let n = widgets.length + 1;
  while (taken.has(`${type}-${n}`)) n += 1;
  return [...widgets, { id: `${type}-${n}`, type, version, config: start.config, x: 0, y: bottom, w: start.w, h: start.h }];
}

export function remove(widgets: Widget[], id: string): Widget[] {
  return widgets.filter((w) => w.id !== id);
}
