import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod, shortPeriod } from "../../i18n/format";
import { opensHref, type Opens } from "../drill";
import { MaybeLink, valueName } from "./common";

export type Month = { period: string; run_id: number | null; value: number | null; count: number | null };
export type MonthsRow = { key: string | null; label: string | null; kind: "value" | "blank" | "other"; counts: (number | null)[] };

/** A measure month by month (ADR 0012): a row for each month, or, with a split, the values down and
 * the months across. Each figure opens its own month's run with the widget's filters. */
export function MeasureByMonth({ label, measure, split, months, table, bars, opens, write }: {
  label: string; measure: string; split?: string | null; months: Month[]; table: MonthsRow[]; bars: boolean; opens: Opens;
  write: (n: number) => string;
}) {
  const { t, i18n } = useTranslation();
  const name = (m: Month) => formatPeriod(m.period, i18n.language as Language);
  const href = (m: Month, count: number | null, part: Record<string, string> = {}) =>
    m.run_id !== null && count ? opensHref(opens, part, m.period, m.run_id) : null;

  if (!split) {
    const longest = Math.max(...months.map((m) => m.value ?? 0), 1);
    return (
      <table className={bars ? "widget-table bars" : "widget-table"} aria-label={label}>
        <thead>
          <tr>
            <th scope="col">{t("dashboards.chart.month")}</th>
            <th scope="col" className="num">{measure === "match_pct" ? t("dashboards.kpi.match_pct") : t("dashboards.chart.devices")}</th>
          </tr>
        </thead>
        <tbody>
          {months.map((m) => (
            <tr key={m.period}>
              <th scope="row">
                <MaybeLink href={href(m, m.count)}>{name(m)}</MaybeLink>
                {bars && m.value !== null && <span className="bar" aria-hidden="true" style={{ width: `${(m.value / longest) * 100}%` }} />}
              </th>
              <td className="num">{m.value === null ? "—" : write(m.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  const figures = (row: string, counts: (number | null)[], link: (m: Month, n: number | null) => string | null) =>
    months.map((m, i) => {
      const n = counts[i] ?? null;
      const text = n === null ? "—" : formatNumber(n);
      return <td key={m.period} className="num"><MaybeLink href={link(m, n)} label={`${row}, ${name(m)}: ${text}`}>{text}</MaybeLink></td>;
    });
  return (
    <table className="widget-table by-month" aria-label={label}>
      <thead>
        <tr>
          <th scope="col">{t(`dashboards.dimension.${split}`)}</th>
          {months.map((m) => (
            <th key={m.period} scope="col" className="num">
              <span aria-hidden="true">{shortPeriod(m.period)}</span><span className="sr-only">{name(m)}</span>
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {table.map((r) => {
          const row = r.kind === "value" ? valueName(t, split, r.label ?? r.key ?? "") : t(`dashboards.measured.${r.kind}`);
          const part: Record<string, string> = r.kind === "blank" ? { blank: split } : { [split]: r.key ?? "" };
          return (
            <tr key={`${r.kind}-${r.key ?? ""}`}>
              <th scope="row">{row}</th>
              {figures(row, r.counts, (m, n) => (r.kind === "other" ? null : href(m, n, part)))}
            </tr>
          );
        })}
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">{t("dashboards.matrix.total")}</th>
          {figures(t("dashboards.matrix.total"), months.map((m) => m.count), (m, n) => href(m, n))}
        </tr>
      </tfoot>
    </table>
  );
}
