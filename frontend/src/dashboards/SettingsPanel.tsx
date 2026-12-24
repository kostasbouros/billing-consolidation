import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import type { Widget } from "./api";
import { MONTHS, chartRefusal, filterRefusal, monthsRefusal, splitRefusal, tidy, type MeasureConfig, type Registry } from "./registry";
import { ValuePicker, isLooked } from "./ValuePicker";
import { MOST_ROWS } from "./widgets/MeasureWidget";
import { valueName, widgetName } from "./widgets/common";

const BLANK = "__blank";

/** The settings of a widget made from a measure. Each change goes straight to the draft, so the
 * dashboard shows it at once. A choice that is not possible stays in view with the reason. `tag`
 * names a box that is typed in, so that undo takes back the whole word. */
export function SettingsPanel({ widget, registry, run, onChange }: {
  widget: Widget; registry: Registry; run?: number; onChange: (config: MeasureConfig, tag?: string) => void;
}) {
  const { t } = useTranslation();
  const config = widget.config as MeasureConfig;
  const measure = registry.measures.find((m) => m.key === config.measure);
  if (!measure) return <p className="muted">{t("dashboards.widget.retired")}</p>;
  const set = (patch: Partial<MeasureConfig>, tag?: string) => {
    const next = { ...config, ...patch };
    onChange(tidy(registry.measures.find((m) => m.key === next.measure) ?? measure, next), tag);
  };
  const dimension = (d: string) => t(`dashboards.dimension.${d}`);
  const why = (reason: string) => t(`dashboards.reason.${reason}`, { measure: t(`dashboards.kpi.${measure.key}`) });
  const option = (value: string, name: string, reason: string | null) => (
    <option key={value} value={value} disabled={reason !== null}>{reason ? `${name}: ${why(reason)}` : name}</option>
  );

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
      <Choice label={t("dashboards.panel.split")} value={config.break_down_by ?? ""} onChange={(v) => set({ break_down_by: v || null, chart: null })}>
        <option value="">{t("dashboards.panel.noSplit")}</option>
        {registry.dimensions.map((d) => option(d.key, dimension(d.key), splitRefusal(measure, config, d.key)))}
      </Choice>
      <Choice label={t("dashboards.panel.months")} value={String(config.months ?? "")} onChange={(v) => set({ months: Number(v) || null, chart: null })}>
        <option value="">{t("dashboards.panel.thisMonth")}</option>
        {MONTHS.map((n) => option(String(n), t(`dashboards.months.${n}`), monthsRefusal(measure)))}
      </Choice>
      <fieldset>
        <legend>{t("dashboards.panel.filter")}</legend>
        {registry.dimensions.map(({ key, values, can_be_blank }) => {
          const refused = filterRefusal(measure, config, key);
          if (refused) return <p key={key} className="muted">{dimension(key)}: {why(refused)}</p>;
          const value = config.filters?.[key] ?? null;
          const blank = config.blank?.includes(key) ?? false;
          if (isLooked(key)) {
            return <ValuePicker key={key} dimension={key} run={run} value={value} blank={blank} allowBlank={can_be_blank}
              onPick={(v, b) => filter(key, v, b)} />;
          }
          return (
            <Choice key={key} label={dimension(key)} value={blank ? BLANK : (value ?? "")}
              onChange={(v) => filter(key, v === "" || v === BLANK ? null : v, v === BLANK)}>
              <option value="">{t("dashboards.edit.any")}</option>
              {values?.map((v) => <option key={v} value={v}>{valueName(t, key, v)}</option>)}
              {can_be_blank && <option value={BLANK}>{t("dashboards.measured.blank")}</option>}
            </Choice>
          );
        })}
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
              {["value_desc", "value_asc", "label"].map((s) => <option key={s} value={s}>{t(`dashboards.panel.${s}`)}</option>)}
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
