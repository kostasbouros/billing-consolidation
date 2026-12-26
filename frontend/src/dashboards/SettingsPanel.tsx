import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { isColumn, isDatePart } from "../route";
import type { Widget } from "./api";
import { isListed, useListed } from "./listed";
import { CHANGES, MONTHS, YEARS, chartRefusal, filterRefusal, monthsRefusal, sorts, splitRefusal, tidy, type MeasureConfig, type Registry } from "./registry";
import { ValuePicker, isLooked } from "./ValuePicker";
import { MOST_ROWS } from "./widgets/MeasureWidget";
import { dimensionName, valueName, widgetName } from "./widgets/common";

const BLANK = "__blank";
const FILES = ["ax", "unit", "invoice"];

/** The settings of a widget made from a measure. Each change goes straight to the draft, so the
 * dashboard shows it at once. A choice that is not possible stays in view with the reason. `tag`
 * names a box that is typed in, so that undo takes back the whole word. */
export function SettingsPanel({ widget, registry, run, onChange }: {
  widget: Widget; registry: Registry; run?: number; onChange: (config: MeasureConfig, tag?: string) => void;
}) {
  const { t } = useTranslation();
  const lists = useListed();
  const [added, setAdded] = useState<string[]>([]); // columns chosen to filter by, before they have a value
  const config = widget.config as MeasureConfig;
  const measure = registry.measures.find((m) => m.key === config.measure);
  if (!measure) return <p className="muted">{t("dashboards.widget.retired")}</p>;
  const set = (patch: Partial<MeasureConfig>, tag?: string) => {
    const next = { ...config, ...patch };
    onChange(tidy(registry.measures.find((m) => m.key === next.measure) ?? measure, next), tag);
  };
  const dimension = (d: string) => dimensionName(t, d);
  const why = (reason: string) => t(`dashboards.reason.${reason}`, { measure: t(`dashboards.kpi.${measure.key}`) });
  const option = (value: string, name: string, reason: string | null) => (
    <option key={value} value={value} disabled={reason !== null}>{reason ? `${name}: ${why(reason)}` : name}</option>
  );

  const columns = registry.dimensions.filter((d) => isColumn(d.key) && measure.filters.includes(d.key));
  const inUse = (d: string) => config.filters?.[d] !== undefined || !!config.blank?.includes(d) || added.includes(d);
  // Category and distributor are offered once someone has made one.
  const main = registry.dimensions.filter((d) => !isColumn(d.key)
    && (!isListed(d.key) || lists[d.key].known.length > 0 || inUse(d.key) || config.break_down_by === d.key));
  /** The columns of each file as a group of options. */
  const byFile = (keys: string[], reason: (d: string) => string | null) => FILES.map((file) => {
    const own = keys.filter((k) => k.startsWith(`${file}.`));
    return own.length > 0 && <optgroup key={file} label={t(`dashboards.column.${file}`)}>{own.map((k) => option(k, dimension(k), reason(k)))}</optgroup>;
  });
  /** The parts of a date are read newest first, not largest first. */
  function split(d: string) {
    const sort = isDatePart(d) ? "label_desc" : isDatePart(config.break_down_by ?? "") ? undefined : config.sort;
    set({ break_down_by: d || null, chart: null, sort });
  }

  function filter(d: string, value: string | null, blank: boolean) {
    const filters = { ...config.filters };
    delete filters[d];
    if (value !== null) filters[d] = value;
    const others = (config.blank ?? []).filter((b) => b !== d);
    set({ filters, blank: blank ? [...others, d] : others });
  }

  return (
    <div className="widget-settings">
      <p className="muted">{t("dashboards.panel.live")}</p>
      <Choice label={t("dashboards.panel.count")} value={config.measure} onChange={(v) => set({ measure: v })}>
        {registry.measures.filter((m) => m.status === "active" || m.key === config.measure)
          .map((m) => <option key={m.key} value={m.key}>{t(`dashboards.kpi.${m.key}`)}</option>)}
      </Choice>
      <p className="muted">{t(`dashboards.measure.${measure.key}`)}</p>
      <Choice label={t("dashboards.panel.split")} value={config.break_down_by ?? ""} onChange={split}>
        <option value="">{t("dashboards.panel.noSplit")}</option>
        {main.map((d) => option(d.key, dimension(d.key), splitRefusal(measure, config, d.key)))}
        {byFile(columns.map((d) => d.key).filter((d) => measure.breakdowns.includes(d)), (d) => splitRefusal(measure, config, d))}
      </Choice>
      <Choice label={t("dashboards.panel.months")} value={String(config.months ?? "")} onChange={(v) => set({ months: Number(v) || null, chart: null })}>
        <option value="">{t("dashboards.panel.thisMonth")}</option>
        {MONTHS.map((n) => option(String(n), t(`dashboards.months.${n}`), monthsRefusal(measure)))}
      </Choice>
      <Choice label={t("dashboards.panel.years")} value={String(config.years ?? "")} onChange={(v) => set({ years: Number(v) || null, chart: null })}>
        <option value="">{t("dashboards.panel.noYears")}</option>
        {YEARS.map((n) => option(String(n), t(`dashboards.years.${n}`), monthsRefusal(measure)))}
      </Choice>
      <Choice label={t("dashboards.panel.change")} value={config.change ?? ""} onChange={(v) => set({ change: v || null, chart: null })}>
        <option value="">{t("dashboards.panel.noChange")}</option>
        {CHANGES.map((c) => option(c, t(`dashboards.panel.${c}`), monthsRefusal(measure)))}
      </Choice>
      <fieldset>
        <legend>{t("dashboards.panel.filter")}</legend>
        {[...main, ...columns.filter((d) => inUse(d.key))].map(({ key, values, can_be_blank }) => {
          const refused = filterRefusal(measure, config, key);
          if (refused) return <p key={key} className="muted">{dimension(key)}: {why(refused)}</p>;
          const value = config.filters?.[key] ?? null;
          const blank = config.blank?.includes(key) ?? false;
          if (isLooked(key)) {
            return <ValuePicker key={key} dimension={key} measure={measure.key} run={run} value={value} blank={blank} allowBlank={can_be_blank}
              onPick={(v, b) => filter(key, v, b)} />;
          }
          return (
            <Choice key={key} label={dimension(key)} value={blank ? BLANK : (value ?? "")}
              onChange={(v) => filter(key, v === "" || v === BLANK ? null : v, v === BLANK)}>
              <option value="">{t("dashboards.edit.any")}</option>
              {values?.map((v) => <option key={v} value={v}>{valueName(t, key, v)}</option>)}
              {isListed(key) && lists[key].choices(value).map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
              {can_be_blank && <option value={BLANK}>{t("dashboards.measured.blank")}</option>}
            </Choice>
          );
        })}
        {columns.length > 0 && (
          <Choice label={t("dashboards.column.filter")} value="" onChange={(v) => setAdded([...added, v])}>
            <option value="">{t("dashboards.column.choose")}</option>
            {byFile(columns.map((d) => d.key).filter((d) => !inUse(d)), (d) => filterRefusal(measure, config, d))}
          </Choice>
        )}
      </fieldset>
      <Choice label={t("dashboards.panel.show")} value={config.chart ?? ""} onChange={(v) => set({ chart: v || null })}>
        <option value="">{t("dashboards.panel.auto")}</option>
        {["number", "bar", "table"].map((c) => option(c, t(`dashboards.panel.${c}`), chartRefusal(measure, config, c)))}
      </Choice>
      <details open>
        <summary>{t("dashboards.panel.more")}</summary>
        <label>{t("dashboards.panel.title")}
          <input value={config.title ?? ""} maxLength={80} placeholder={widgetName(t, { ...widget, config: { ...config, title: null } })}
            onChange={(e) => set({ title: e.target.value }, `${widget.id}:title`)} />
        </label>
        {config.break_down_by && (
          <>
            <Choice label={t("dashboards.panel.sort")} value={config.sort ?? "value_desc"} onChange={(v) => set({ sort: v })}>
              {sorts(config).map((s) => <option key={s} value={s}>{t(`dashboards.panel.${s}`)}</option>)}
            </Choice>
            <label>{t("dashboards.panel.rows")}
              <input type="number" min={1} max={MOST_ROWS} placeholder="10" value={config.limit ?? ""}
                onChange={(e) => {
                  const n = Math.trunc(Number(e.target.value));
                  set({ limit: n > 0 ? Math.min(MOST_ROWS, n) : undefined }, `${widget.id}:rows`);
                }} />
            </label>
          </>
        )}
      </details>
    </div>
  );
}

function Choice({ label, value, onChange, children }: {
  label: string; value: string; onChange: (value: string) => void; children: ReactNode;
}) {
  return <label>{label}<select value={value} onChange={(e) => onChange(e.target.value)}>{children}</select></label>;
}
