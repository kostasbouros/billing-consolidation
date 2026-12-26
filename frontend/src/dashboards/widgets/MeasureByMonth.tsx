import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod, shortPeriod } from "../../i18n/format";
import { opensHref, type Opens } from "../drill";
import { MaybeLink, dimensionName, restName, signed, useValueName } from "./common";

/** One month, or with `year` a year as its last loaded month (`period`). The change is against
 * `compared_with`; without one there is nothing to compare with. */
export type Month = {
  period: string | null; year?: number | null; run_id: number | null; value: number | null; count: number | null;
  compared_with?: string | null; change?: number | null; percent?: number | null;
};
export type MonthsRow = {
  key: string | null; label: string | null; kind: "value" | "blank" | "other"; counts: (number | null)[];
  changes?: (number | null)[]; percents?: (number | null)[];
};

/** A measure over months and years (ADR 0012, 0014): a row for each, or, with a split, the values
 * down and the months across. With `change` each has its growth, worked out by the server. A figure
 * opens its own month's run with the widget's filters. */
export function MeasureByMonth({ label, counts, split, months, table, bars, opens, change, better, percent }: {
  label: string; /** What is counted, as a heading. */ counts: string; split?: string | null; months: Month[]; table: MonthsRow[]; bars: boolean;
  opens: Opens; change?: string | null; better: string | null; /** Match %, which grows in points. */ percent: boolean;
}) {
  const { t, i18n } = useTranslation();
  const named = useValueName();
  const full = (period: string) => formatPeriod(period, i18n.language as Language);
  const name = (m: Month) => (!m.year ? full(m.period!) : m.period ? t("dashboards.measured.yearTo", { year: m.year, month: full(m.period) }) : String(m.year));
  // A month against the month before needs no words; anything else says what it is against.
  const against = (m: Month) => (change && m.compared_with && (m.year || change === "year_before") ? m.compared_with : null);
  const href = (m: Month, count: number | null, part: Record<string, string> = {}) =>
    m.run_id !== null && m.period && count ? opensHref(opens, part, m.period, m.run_id) : null;
  const write = (n: number) => `${formatNumber(n, percent ? 2 : 0)}${percent ? "%" : ""}`;
  const by = (n: number | null | undefined) => (typeof n === "number" ? signed(n, (v) => formatNumber(v, percent ? 2 : 0)) : "—");
  const share = (n: number | null | undefined) => (typeof n === "number" ? `${signed(n, (v) => formatNumber(v, 1))}%` : "—");
  const verdict = (n: number | null | undefined) => (!n || !better ? "" : n > 0 === (better === "higher") ? " better" : " worse");

  if (!split) {
    const longest = Math.max(...months.map((m) => m.value ?? 0), 1);
    return (
      <table className={bars ? "widget-table bars" : "widget-table"} aria-label={label}>
        <thead>
          <tr>
            <th scope="col">{t("dashboards.chart.month")}</th>
            <th scope="col" className="num">{counts}</th>
            {change && <th scope="col" className="num">{t(`dashboards.measured.${percent ? "changePoints" : "change"}`)}</th>}
            {change && !percent && <th scope="col" className="num">%</th>}
          </tr>
        </thead>
        <tbody>
          {months.map((m) => (
            <tr key={`${m.year ?? ""}-${m.period}`}>
              <th scope="row">
                <MaybeLink href={href(m, m.count)}>{name(m)}</MaybeLink>
                {against(m) && <span className="growth">{t("dashboards.measured.against", { month: full(against(m)!) })}</span>}
                {bars && m.value !== null && <span className="bar" aria-hidden="true" style={{ width: `${(m.value / longest) * 100}%` }} />}
              </th>
              <td className="num">{m.value === null ? "—" : write(m.value)}</td>
              {change && <td className="num"><span className={`change${verdict(m.change)}`}>{by(m.change)}</span></td>}
              {change && !percent && <td className="num"><span className={`change${verdict(m.change)}`}>{share(m.percent)}</span></td>}
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  const figures = (row: string, given: Pick<MonthsRow, "counts" | "changes" | "percents">, link: (m: Month, n: number | null) => string | null) =>
    months.map((m, i) => {
      const n = given.counts[i] ?? null;
      const text = n === null ? "—" : formatNumber(n);
      const grown = given.changes?.[i] ?? null;
      return (
        <td key={`${m.year ?? ""}-${m.period}`} className="num">
          <MaybeLink href={link(m, n)} label={`${row}, ${name(m)}: ${text}`}>{text}</MaybeLink>
          {change && n !== null && <span className={`growth${verdict(grown)}`}>{grown === null ? "—" : `${by(grown)} (${share(given.percents?.[i])})`}</span>}
        </td>
      );
    });
  return (
    <table className="widget-table by-month" aria-label={label}>
      <thead>
        <tr>
          <th scope="col">{dimensionName(t, split)}</th>
          {months.map((m) => {
            const base = against(m);
            return (
              <th key={`${m.year ?? ""}-${m.period}`} scope="col" className="num">
                <span aria-hidden="true">
                  {m.year ?? shortPeriod(m.period!)}
                  {(m.year || base) && <span className="growth">{[m.year && m.period && shortPeriod(m.period), base && t("dashboards.measured.vs", { month: shortPeriod(base) })].filter(Boolean).join(" ")}</span>}
                </span>
                <span className="sr-only">{name(m)}{base && `, ${t("dashboards.measured.against", { month: full(base) })}`}</span>
              </th>
            );
          })}
        </tr>
      </thead>
      <tbody>
        {table.map((r) => {
          const row = r.kind === "value" ? named(split, r.key ?? "", r.label) : restName(t, split, r.kind);
          const part: Record<string, string> = r.kind === "blank" ? { blank: split } : { [split]: r.key ?? "" };
          return (
            <tr key={`${r.kind}-${r.key ?? ""}`}>
              <th scope="row">{row}</th>
              {figures(row, r, (m, n) => (r.kind === "other" ? null : href(m, n, part)))}
            </tr>
          );
        })}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">{t("dashboards.matrix.total")}</th>
          {figures(t("dashboards.matrix.total"),
            { counts: months.map((m) => m.value), changes: months.map((m) => m.change ?? null), percents: months.map((m) => m.percent ?? null) }, (m, n) => href(m, n))}
        </tr>
      </tfoot>
    </table>
  );
}
