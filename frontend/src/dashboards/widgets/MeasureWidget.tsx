import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { isElsewhere, opensHref, type Opens } from "../drill";
import { FROM_FILES } from "../registry";
import { FilterLine, MaybeLink, dimensionName, restName, useValueName, widgetName, type ViewProps } from "./common";
import { MeasureByMonth, type Month, type MonthsRow } from "./MeasureByMonth";
import { Change } from "./TeamKpiCard";

type Row = { key: string | null; label: string | null; kind: "value" | "blank" | "other"; count: number };
type Data = {
  value: number | null; previous: number | null; previous_reason: string | null; better: string | null;
  chart: "number" | "bar" | "table"; rows: Row[]; rows_not_shown: number; parts_add_up: boolean; opens: Opens;
  /** Only for a widget over several months, oldest first. */ months?: Month[]; table?: MonthsRow[];
};

/** The most rows the server gives (MeasureConfig.limit). */
export const MOST_ROWS = 50;

/** Any approved measure (ADR 0012) as a number, bars or a table. Every figure, "Other" included,
 * comes from the server; the links are the server's `opens` plus the part that was clicked. */
export function MeasureWidget({ widget, data, period, run, permissions = [], onMore }: ViewProps) {
  const { t } = useTranslation();
  const { value, previous, previous_reason, better, chart, rows = [], rows_not_shown, parts_add_up, opens, months, table = [] } = data as Data;
  const measure = String(widget.config?.measure);
  const split = widget.config?.break_down_by as string | null | undefined;
  const title = widgetName(t, widget);
  const percent = measure === "match_pct";
  const files = FROM_FILES.has(measure);
  const counts = files ? t(`dashboards.kpi.${measure}`) : percent ? t("dashboards.kpi.match_pct") : t("dashboards.chart.devices");
  const write = (n: number) => formatNumber(n, percent ? 2 : 0);
  const linked = !!opens.count && (measure !== "open_cases" || permissions.includes("cases:read"));
  const all = opensHref(opens, {}, period, run);

  return (
    <div className="kpi-card measure">
      <h3>{title}</h3>
      <FilterLine widget={widget} />
      {months ? (
        <>
          <MeasureByMonth label={title} counts={counts} split={split} months={months} table={table} bars={chart === "bar"} opens={opens}
            change={widget.config?.change as string | null | undefined} better={better} percent={percent} />
          <MonthNotes months={months} files={files} growth={!!widget.config?.change} />
        </>
      ) : <>
      <p className="kpi-value num">{value === null ? "—" : `${write(value)}${percent ? "%" : ""}`}</p>
      {previous !== null ? <Change now={value} before={previous} better={better} write={write} points={percent} />
        : <p className="muted">{previous_reason === "as_of_today" ? t("dashboards.kpiCard.today") : `— · ${t(`dashboards.measured.${files ? "noEarlierFile" : "noEarlier"}`)}`}</p>}
      {split && chart !== "number" && (rows.length === 0 ? <p className="muted">{t(`dashboards.measured.${files ? "noLines" : "nothing"}`)}</p> : (
        <Parts label={title} counts={counts} split={split} rows={rows} bars={chart === "bar"}
          href={(r) => (files || r.kind === "other" ? null
            : opensHref(opens, r.kind === "blank" ? { blank: split } : { [split]: r.key ?? "" }, period, run))} />
      ))}
      </>}
      {split && (rows_not_shown > 0 || !parts_add_up) && rows.length + table.length > 0 && (
        <p className="muted">
          {[rows_not_shown > 0 && t("dashboards.measured.notShown", { count: rows_not_shown, n: formatNumber(rows_not_shown) }),
            !parts_add_up && t(`dashboards.measured.${files ? "severalLines" : "several"}`)].filter(Boolean).join(" ")}
        </p>
      )}
      <div className="row measure-foot">
        {linked && !months && <a href={all}>{isElsewhere(opens)
          ? t("dashboards.measured.openList") : t("dashboards.measured.open", { count: opens.count!, n: formatNumber(opens.count!) })}</a>}
        {rows_not_shown > 0 && onMore && Number(widget.config?.limit ?? 10) < MOST_ROWS && (
          <button type="button" className="secondary" onClick={onMore}>{t("dashboards.measured.showMore")}</button>
        )}
      </div>
      <details>
        <summary>{t("dashboards.measured.how")}</summary>
        <p>{t(`dashboards.measure.${measure}`)}</p>
      </details>
    </div>
  );
}

/** Where the figures of the months come from, and why some are missing. */
function MonthNotes({ months, files, growth }: { months: Month[]; files: boolean; growth: boolean }) {
  const { t } = useTranslation();
  const last = months.at(-1);
  const alone = growth && last?.year && last.value !== null && !last.compared_with ? last.year : null;
  const notes = [
    t(`dashboards.measured.${files ? "filesNote" : "monthsNote"}`),
    months.some((m) => m.value === null) && t(`dashboards.measured.${files ? "noFile" : "noRun"}`),
    alone && t(`dashboards.measured.${files ? "noYearFile" : "noYearRun"}`, { year: alone, before: alone - 1 }),
  ];
  return <p className="muted">{notes.filter(Boolean).join(" ")}</p>;
}

/** The parts of a number. A bar chart is the same table with a bar under each name, so it reads
 * the same with a screen reader and shows the same figures. */
function Parts({ label, counts, split, rows, bars, href }: {
  label: string; counts: string; split: string; rows: Row[]; bars: boolean; href: (row: Row) => string | null;
}) {
  const { t } = useTranslation();
  const named = useValueName();
  const longest = Math.max(...rows.map((r) => r.count), 1);
  return (
    <table className={bars ? "widget-table bars" : "widget-table"} aria-label={label}>
      <thead>
        <tr>
          <th scope="col">{dimensionName(t, split)}</th>
          <th scope="col" className="num">{counts}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.kind}-${r.key ?? ""}`}>
            <th scope="row">
              <MaybeLink href={href(r)}>{r.kind === "value" ? named(split, r.key ?? "", r.label) : restName(t, split, r.kind)}</MaybeLink>
              {bars && <span className={`bar ${r.kind}`} aria-hidden="true" style={{ width: `${(r.count / longest) * 100}%` }} />}
            </th>
            <td className="num">{formatNumber(r.count)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
