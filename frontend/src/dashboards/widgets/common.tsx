import type { TFunction } from "i18next";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { DIMENSIONS, isColumn } from "../../route";
import type { Widget } from "../api";
import { widgetHref } from "../drill";
import { useListed } from "../listed";

/** What every widget view gets: the widget, its data, and the month and run it was asked for. */
export type ViewProps = { widget: Widget; data: Record<string, unknown>; period?: string; run?: number; permissions?: string[];
  /** Asks for as many rows as the server gives; only the general widget offers it. */ onMore?: () => void };

/** A link to Devices for this widget (or one of its parts), or null when the grid can't show the
 * same count. */
export function useDrill(widget: Widget, period?: string, run?: number) {
  return (extra: Record<string, string> = {}) => widgetHref(widget, extra, period, run);
}

/** A label that is a link where there is one; `label` names a link whose text is only a number. */
export function MaybeLink({ href, label, children }: { href: string | null; label?: string; children: ReactNode }) {
  return href ? <a href={href} aria-label={label}>{children}</a> : <>{children}</>;
}

/** "+3" / "−3" / "0", with a real minus sign. */
export function signed(n: number, format: (n: number) => string): string {
  return n > 0 ? `+${format(n)}` : n < 0 ? `−${format(-n)}` : format(0);
}

/** A dimension, or a column of the files, in words: "Product", "Service start: year". */
export function dimensionName(t: TFunction, key: string): string {
  if (!isColumn(key)) return t(`dashboards.dimension.${key}`);
  const [file, column, part] = key.split(".");
  const name = t(`dashboards.dimension.${file}.${column}`);
  return part ? t("dashboards.column.part", { name, part: t(`dashboards.column.${part}`) }) : name;
}

/** The widget's own filters in words, e.g. "Customer 542655552 · Region Greece". */
export function FilterLine({ widget }: { widget: Widget }) {
  const { t } = useTranslation();
  const named = useValueName();
  const filters = (widget.config?.filters ?? {}) as Record<string, unknown>;
  // In the catalogue's order, whatever order they were saved in.
  const parts = [...DIMENSIONS, ...Object.keys(filters).filter(isColumn).sort()].flatMap((k) => {
    const v = filters[k];
    return typeof v === "string" && v !== "" ? [`${dimensionName(t, k)} ${named(k, v)}`] : [];
  });
  const blank = (widget.config?.blank ?? []) as string[];
  parts.push(...blank.map((b) => `${dimensionName(t, b)} ${t("dashboards.measured.blank")}`));
  return parts.length ? <p className="muted widget-filters">{parts.join(" · ")}</p> : null;
}

/** Fixed values (region, unit status, outcome) in words; free text as typed. */
export function valueName(t: (key: string) => string, dimension: string, value: string): string {
  if (dimension === "region" || dimension === "unit_status" || dimension === "outcome") {
    return t(`dashboards.${dimension}.${value}`);
  }
  return value;
}

/** valueName(), and a category or distributor by its name in the portal's list. `label` is the
 * server's own name for the value, such as a customer's. */
export function useValueName() {
  const { t } = useTranslation();
  const lists = useListed();
  return (dimension: string, value: string, label?: string | null) =>
    dimension === "category" ? lists.category.label(value)
      : dimension === "distributor" ? lists.distributor.label(value, label)
      : valueName(t, dimension, label ?? value);
}

/** What a part of a split without a value of its own is called: the devices with none, or the rest. */
export function restName(t: TFunction, split: string, kind: "blank" | "other"): string {
  return kind === "blank" && split === "distributor" ? t("imports.distributor.none") : t(`dashboards.measured.${kind}`);
}

/** What a widget is called on screen: a KPI card by its KPI, a measure by its own title or by what
 * it counts and splits by, the rest by their type. */
export function widgetName(t: TFunction, widget: Widget): string {
  if (widget.type === "measure") {
    const { title, measure, break_down_by: split, months, years, change } = (widget.config ?? {}) as Record<string, string | null | undefined>;
    if (title?.trim()) return title.trim();
    const by = split && (isColumn(split) ? t("dashboards.by.column", { name: dimensionName(t, split) }) : t(`dashboards.by.${split}`));
    return [
      `${t(`dashboards.kpi.${measure}`)}${by ? ` ${by}` : ""}`,
      ...(months ? [t(`dashboards.months.${months}`)] : []),
      ...(years ? [t(`dashboards.years.${years}`)] : []),
      ...(change ? [t(`dashboards.growth.${change}`)] : []),
    ].join(" · ");
  }
  return widget.type === "kpi_card" ? t(`dashboards.kpi.${String(widget.config?.kpi)}`) : t(`dashboards.widget.${widget.type}`);
}
