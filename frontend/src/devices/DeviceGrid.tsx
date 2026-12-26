import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { isRow } from "../analysis/keys";
import { ariaSort, type Sorting } from "../analysis/sorting";
import type { Column } from "../analysis/table";
import { valueName } from "../dashboards/widgets/common";
import type { Listed } from "../dashboards/listed";
import type { Device } from "./pages";

/** The tick boxes, for those who may mark devices. */
export type Picking = { picked: ReadonlySet<string>; toggle: (key: string) => void };

const ROW = 36;
/** Ask for the next page when the last drawn row is this close to the loaded end. */
const NEAR = 20;

/** lists: the categories and distributors people keep; without any, there is no column for them. */
export function deviceColumns(t: (k: string) => string, { category, distributor }: Listed): Column<Device>[] {
  return [
    { key: "device", label: t("analysis.col.device"), value: (d) => d.device_key, id: true },
    { key: "outcome", label: t("dashboards.dimension.outcome"), value: (d) => valueName(t, "outcome", d.outcome) },
    ...(category.known.length ? [{ key: "category", label: t("dashboards.dimension.category"), value: (d: Device) => (d.category ? category.name(d.category) : null) }] : []),
    { key: "customer", label: t("dashboards.dimension.customer"), value: (d) => d.customer_name },
    { key: "company", label: t("dashboards.dimension.company"), value: (d) => d.td_company ?? null },
    ...(distributor.known.length ? [{ key: "distributor", label: t("dashboards.dimension.distributor"), value: (d: Device) => distributor.name(d.distributor_id) }] : []),
    { key: "unit", label: t("analysis.col.unitName"), value: (d) => d.td_unit_name ?? null },
    { key: "vehicle", label: t("analysis.col.vehicle"), value: (d) => d.ax_vehicle ?? null },
    { key: "ax_product", label: t("analysis.col.axProduct"), value: (d) => d.ax_products.join(", ") || null },
    { key: "mark", label: t("analysis.mark.title"), value: (d) => markText(t, d) },
    { key: "unit_status", label: t("dashboards.dimension.unit_status"), value: (d) => (d.unit_status ? valueName(t, "unit_status", d.unit_status) : null) },
    { key: "region", label: t("dashboards.dimension.region"), value: (d) => (d.td_region ? valueName(t, "region", d.td_region) : null) },
  ];
}

/** What a person set by hand: "WITH U CAR · Not billable". */
export function markText(t: (k: string) => string, d: Device): string | null {
  return [d.mark?.product, d.mark?.status && t(`cases.codes.${d.mark.status}`)].filter(Boolean).join(" · ") || null;
}

/** Every loaded device in one scrolling list; only the rows in view are drawn. */
export function DeviceGrid({ rows, columns, sorting, selected, focusSelected, onOpen, onSelect, onNearEnd, picking }: {
  rows: Device[]; columns: Column<Device>[]; sorting: Sorting; selected: number; focusSelected: boolean; onOpen: (i: number) => void;
  /** End and Home on a row select the last or the first loaded device (the grid scrolls to it). */
  onSelect: (i: number) => void; onNearEnd: () => void; picking?: Picking;
}) {
  const { t } = useTranslation();
  // The selected device, wherever a sort puts it: a new order moves neither the focus nor the list.
  const chosen = rows[selected]?.device_key;
  const scroller = useRef<HTMLDivElement>(null);
  const v = useVirtualizer({
    count: rows.length, getScrollElement: () => scroller.current, estimateSize: () => ROW, overscan: 10,
  });
  const items = v.getVirtualItems();
  const last = items.at(-1)?.index ?? -1;

  useEffect(() => {
    if (last >= rows.length - NEAR) onNearEnd();
  }, [last, rows.length, onNearEnd]);

  useEffect(() => {
    if (selected >= 0) v.scrollToIndex(selected, { align: "auto" });
  }, [chosen, v]);

  // The selected row takes the focus (not while a drawer is open), so Enter opens it and closing
  // the drawer gives focus back to it. A row scrolled into view is drawn a frame later.
  useEffect(() => {
    if (selected < 0 || !focusSelected) return;
    const focus = () => scroller.current?.querySelector<HTMLElement>(`[data-row="${selected}"]`)?.focus({ preventScroll: true });
    focus();
    const frame = requestAnimationFrame(focus);
    return () => cancelAnimationFrame(frame);
  }, [chosen, focusSelected]);

  const template = { gridTemplateColumns: `${picking ? "1.5rem " : ""}minmax(9.5rem, 1.1fr) repeat(${columns.length - 1}, minmax(6.75rem, 1fr))` };
  return (
    <div role="table" aria-label={t("analysis.devices.grid")} aria-rowcount={rows.length + 1} className="vgrid">
      <div role="rowgroup">
        <div role="row" className="vrow head" style={template}>
          {picking && <span role="columnheader"><span className="sr-only">{t("cases.pick")}</span></span>}
          {columns.map((c) => (
            <span key={c.key} role="columnheader" aria-sort={ariaSort(sorting.sort, c.key)}>
              <button type="button" className="sort" onClick={() => sorting.sortBy(c.key)}>{c.label}</button>
            </span>
          ))}
        </div>
      </div>
      <div ref={scroller} className="vscroll" data-testid="device-scroller" onKeyDown={(e) => {
        if (!isRow(e.target) || !rows.length || (e.key !== "End" && e.key !== "Home")) return;
        e.preventDefault();
        onSelect(e.key === "End" ? rows.length - 1 : 0);
      }}>
        <div role="rowgroup" style={{ height: v.getTotalSize(), position: "relative" }}>
          {items.map((item) => {
            const d = rows[item.index]!;
            return (
              <div key={d.device_key} role="row" aria-rowindex={item.index + 2} data-row={item.index} tabIndex={-1}
                aria-selected={item.index === selected ? true : undefined}
                className="vrow" onClick={() => onOpen(item.index)}
                style={{ ...template, position: "absolute", top: 0, left: 0, right: 0, height: ROW, transform: `translateY(${item.start}px)` }}>
                {picking && (
                  // The whole cell belongs to the box, so a near miss does not open the device.
                  <label role="cell" className="pick" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" checked={picking.picked.has(d.device_key)} onChange={() => picking.toggle(d.device_key)}
                      aria-label={t("cases.pickOne", { key: d.device_key })} />
                  </label>
                )}
                {columns.map((c, at) => {
                  const text = c.value(d) ?? "";
                  // The first cell is a button, so Tab reaches the row; its click is the row's own.
                  // A cut-off value is whole in the tooltip.
                  return (
                    <span key={c.key} role="cell" title={String(text) || undefined}>
                      {at === 0 ? <button type="button" className="link cell">{text}</button> : text}
                    </span>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
