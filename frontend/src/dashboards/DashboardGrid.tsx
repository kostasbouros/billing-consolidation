import type React from "react";
import { useRef, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import ReactGridLayout, { useContainerWidth, type Layout } from "react-grid-layout";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";
import type { Widget } from "./api";
import { COLS, ordered } from "./layout";

/** Narrower than this (px), the grid's columns no longer hold a KPI card. */
const STACK_BELOW = 900;

export type Step = { dx?: number; dy?: number; dw?: number; dh?: number };
const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
/** Parts of a widget with a click of their own, so they neither drag it nor open its settings. */
const CONTROLS = "a, button, input, select, textarea, summary, label";

/** The widgets on a 12-column grid. Dragging and resizing are on only while editing; a change
 * made with the mouse comes back through `onChange` with the new places, and an arrow key on a widget
 * (with Shift: its size) through `onStep`. A click on a widget is `onOpen`. Widgets are given in
 * reading order, so the keyboard and screen readers go through them as they look. */
export function DashboardGrid({ widgets, editing, onChange, onStep, onOpen, describedBy, render, label }: {
  widgets: Widget[];
  /** The widget's name, for its region: a widget can overflow and scroll, so the keyboard must reach it. */
  label: (widget: Widget) => string;
  editing: boolean;
  onChange?: (widgets: Widget[]) => void;
  onStep: (id: string, step: Step) => void;
  onOpen: (id: string) => void;
  /** The id of the text that says how to arrange, while editing. */
  describedBy: string;
  render: (widget: Widget) => ReactNode;
}) {
  const { width, containerRef } = useContainerWidth();
  const pressed = useRef({ x: 0, y: 0 });
  const list = ordered(widgets);
  const layout: Layout = list.map((w) => ({ i: w.id, x: w.x, y: w.y, w: w.w, h: w.h }));

  function placed(next: Layout) {
    if (!onChange) return;
    const at = new Map(next.map((l) => [l.i, l]));
    const moved = widgets.map((w) => {
      const l = at.get(w.id);
      return l && (l.x !== w.x || l.y !== w.y || l.w !== w.w || l.h !== w.h) ? { ...w, x: l.x, y: l.y, w: l.w, h: l.h } : w;
    });
    if (moved.some((w, i) => w !== widgets[i])) onChange(moved);
  }

  function key(e: KeyboardEvent, id: string) {
    const arrow = ARROWS[e.key];
    if (!arrow || (e.target as Element).closest("input, select, textarea")) return;
    e.preventDefault();
    const [x, y] = arrow;
    onStep(id, e.shiftKey ? { dw: x, dh: y } : { dx: x, dy: y });
  }

  function click(e: MouseEvent, id: string) {
    const dragged = Math.hypot(e.clientX - pressed.current.x, e.clientY - pressed.current.y) > 3;
    if (!dragged && !(e.target as Element).closest(`${CONTROLS}, .react-resizable-handle`)) onOpen(id);
  }

  // Too narrow for twelve columns: the widgets go one under the other, each as tall as it needs.
  if (!editing && width < STACK_BELOW) {
    return (
      <div ref={containerRef} className="dashboard-stack">
        {list.map((w) => (
          <section key={w.id} id={`widget-${w.id}`} className={w.type === "kpi_card" ? "widget kpi" : "widget"} aria-label={label(w)} tabIndex={0}>{render(w)}</section>
        ))}
      </div>
    );
  }

  return (
    <div ref={containerRef} className={editing ? "dashboard-grid editing" : "dashboard-grid"}>
      <ReactGridLayout width={width} layout={layout} gridConfig={{ cols: COLS, rowHeight: 40 }}
        dragConfig={{ enabled: editing, cancel: CONTROLS }}
        resizeConfig={{
          enabled: editing,
          handles: ["s", "e", "se"],
          // The library's own handle is a slider named in English ("Resize southeast"). Shift and
          // an arrow key do the same, so this one is for the mouse only.
          handleComponent: (axis, ref) => (
            <span ref={ref as React.Ref<HTMLSpanElement>} className={`react-resizable-handle react-resizable-handle-${axis}`} aria-hidden="true" />
          ),
        }}
        // Not onLayoutChange: it also answers a key press, late, and would undo the next one.
        onDragStop={placed} onResizeStop={placed}>
        {list.map((w) => (
          <section key={w.id} id={`widget-${w.id}`} className="widget" aria-label={label(w)} tabIndex={0}
            {...(editing && {
              "aria-describedby": describedBy,
              onKeyDown: (e: KeyboardEvent) => key(e, w.id),
              onPointerDownCapture: (e: MouseEvent) => { pressed.current = { x: e.clientX, y: e.clientY }; },
              onClick: (e: MouseEvent) => click(e, w.id),
            })}>{render(w)}</section>
        ))}
      </ReactGridLayout>
    </div>
  );
}
