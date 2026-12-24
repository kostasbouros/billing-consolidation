import type React from "react";
import type { ReactNode } from "react";
import ReactGridLayout, { useContainerWidth, type Layout } from "react-grid-layout";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";
import type { Widget } from "./api";
import { COLS, ordered } from "./layout";

/** Narrower than this (px), the grid's columns no longer hold a KPI card. */
const STACK_BELOW = 900;

/** The widgets on a 12-column grid. Dragging and resizing are on only while editing; a change
 * made with the mouse comes back through `onChange` with the new places. Widgets are given in
 * reading order, so the keyboard and screen readers go through them as they look. */
export function DashboardGrid({ widgets, editing, onChange, render, label }: {
  widgets: Widget[];
  /** The widget's name, for its region: a widget can overflow and scroll, so the keyboard must reach it. */
  label: (widget: Widget) => string;
  editing: boolean;
  onChange?: (widgets: Widget[]) => void;
  render: (widget: Widget) => ReactNode;
}) {
  const { width, containerRef } = useContainerWidth();
  const list = ordered(widgets);
  const layout: Layout = list.map((w) => ({ i: w.id, x: w.x, y: w.y, w: w.w, h: w.h }));

  function placed(next: Layout) {
    if (!editing || !onChange) return;
    const at = new Map(next.map((l) => [l.i, l]));
    const moved = widgets.map((w) => {
      const l = at.get(w.id);
      return l && (l.x !== w.x || l.y !== w.y || l.w !== w.w || l.h !== w.h) ? { ...w, x: l.x, y: l.y, w: l.w, h: l.h } : w;
    });
    if (moved.some((w, i) => w !== widgets[i])) onChange(moved);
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
    <div ref={containerRef} className="dashboard-grid">
      <ReactGridLayout width={width} layout={layout} gridConfig={{ cols: COLS, rowHeight: 40 }}
        dragConfig={{ enabled: editing, cancel: "a, button, input, select, textarea" }}
        resizeConfig={{
          enabled: editing,
          // The library's own handle is a slider named in English ("Resize southeast"). Each widget
          // has wider/narrower/taller/shorter buttons instead, so this one is for the mouse only.
          handleComponent: (axis, ref) => (
            <span ref={ref as React.Ref<HTMLSpanElement>} className={`react-resizable-handle react-resizable-handle-${axis}`} aria-hidden="true" />
          ),
        }}
        onLayoutChange={placed}>
        {list.map((w) => (
          <section key={w.id} id={`widget-${w.id}`} className="widget" aria-label={label(w)} tabIndex={0}>{render(w)}</section>
        ))}
      </ReactGridLayout>
    </div>
  );
}
