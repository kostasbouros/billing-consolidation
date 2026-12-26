import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import type { Widget, WidgetType } from "./api";
import { isListed, useListed } from "./listed";
import { settingsShape } from "./schema";
import { ValuePicker, isLooked } from "./ValuePicker";
import { valueName } from "./widgets/common";

/** A widget's settings, offered as the catalogue allows: its KPI, how many rows, and a value for
 * each filter (fixed values as a list, the rest typed, or with `picker` picked from the run). Empty
 * filters are left out. */
export function WidgetSettings({ widget, type, name, picker = false, run, onApply, onCancel }: {
  picker?: boolean; run?: number; widget: Widget; type: WidgetType; name: string; onApply: (config: Record<string, unknown>) => void; onCancel: () => void;
}) {
  const { t } = useTranslation();
  const lists = useListed();
  const shape = settingsShape(type);
  const config = widget.config ?? {};
  const [kpi, setKpi] = useState(String(config.kpi ?? shape.kpis?.[0] ?? ""));
  const [count, setCount] = useState(String(shape.count ? (config[shape.count.key] ?? "") : ""));
  const [filters, setFilters] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries((config.filters ?? {}) as Record<string, unknown>).map(([k, v]) => [k, typeof v === "string" ? v : ""])),
  );

  function apply(e: FormEvent) {
    e.preventDefault();
    const next: Record<string, unknown> = {};
    if (shape.kpis) next.kpi = kpi;
    if (shape.count && count !== "") next[shape.count.key] = Number(count);
    if (shape.filters.length) {
      const kept = Object.fromEntries(shape.filters.map((f) => [f.dimension, (filters[f.dimension] ?? "").trim()]).filter(([, v]) => v !== ""));
      if (Object.keys(kept).length) next.filters = kept;
    }
    onApply(next);
  }

  const label = t("dashboards.edit.settingsOf", { name });
  return (
    <form className="widget-settings" aria-label={label} onSubmit={apply}>
      {shape.kpis && (
        <label>{t("dashboards.edit.kpi")}
          <select value={kpi} onChange={(e) => setKpi(e.target.value)}>
            {shape.kpis.map((k) => <option key={k} value={k}>{t(`dashboards.kpi.${k}`)}</option>)}
          </select>
        </label>
      )}
      {shape.count && (
        <label>{t("dashboards.edit.count")}
          <input type="number" min={shape.count.min} max={shape.count.max} value={count} onChange={(e) => setCount(e.target.value)} />
        </label>
      )}
      {shape.filters.map(({ dimension, values }) => isListed(dimension) ? (lists[dimension].known.length > 0 || filters[dimension]) && (
        <label key={dimension}>{t(`dashboards.dimension.${dimension}`)}
          <select value={filters[dimension] ?? ""} onChange={(e) => setFilters({ ...filters, [dimension]: e.target.value })}>
            <option value="">{t("dashboards.edit.any")}</option>
            {lists[dimension].choices(filters[dimension] || null).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </label>
      ) : picker && isLooked(dimension) ? (
        <ValuePicker key={dimension} dimension={dimension} run={run} value={filters[dimension] || null} blank={false}
          onPick={(v) => setFilters({ ...filters, [dimension]: v ?? "" })} />
      ) : (
        <label key={dimension}>{t(`dashboards.dimension.${dimension}`)}
          {values ? (
            <select value={filters[dimension] ?? ""} onChange={(e) => setFilters({ ...filters, [dimension]: e.target.value })}>
              <option value="">{t("dashboards.edit.any")}</option>
              {values.map((v) => <option key={v} value={v}>{valueName(t, dimension, v)}</option>)}
            </select>
          ) : (
            <input value={filters[dimension] ?? ""} onChange={(e) => setFilters({ ...filters, [dimension]: e.target.value })} />
          )}
        </label>
      ))}
      <div className="row">
        <button type="submit">{t("common.apply")}</button>
        <button type="button" onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </form>
  );
}
