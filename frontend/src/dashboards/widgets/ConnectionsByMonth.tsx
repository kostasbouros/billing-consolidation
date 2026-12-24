import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod } from "../../i18n/format";
import type { ViewProps } from "./common";

type Row = { opening: number | null; new: number | null; disconnected: number | null; closing: number | null; churn: number | null };
type Month = Row & { period: string };

const count = (n: number | null) => (n === null ? "—" : formatNumber(n));
const percent = (n: number | null) => (n === null ? "—" : `${formatNumber(n, 2)}%`);

/** B2B or B2C connections from January to the month on screen: how many were added and lost. */
export function ConnectionsByMonth({ widget, data }: ViewProps) {
  const { t, i18n } = useTranslation();
  const months = data.months as Month[];
  const year = data.year as Pick<Row, "new" | "disconnected" | "churn">;
  const title = t(`dashboards.widget.${widget.type}`);
  return (
    <>
      <h3>{title}</h3>
      <p className="muted widget-filters">{t(`dashboards.connections.${widget.type}Note`)}</p>
      <table className="widget-table" aria-label={title}>
        <thead>
          <tr>
            <th scope="col">{t("dashboards.chart.month")}</th>
            {["opening", "new", "disconnected", "closing", "churn"].map((k) => (
              <th key={k} scope="col" className="num">{t(`dashboards.connections.${k}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {months.map((m) => (
            <tr key={m.period}>
              <th scope="row">{formatPeriod(m.period, i18n.language as Language)}</th>
              <td className="num">{count(m.opening)}</td>
              <td className="num">{count(m.new)}</td>
              <td className="num">{count(m.disconnected)}</td>
              <td className="num">{count(m.closing)}</td>
              <td className="num">{percent(m.churn)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">{t("dashboards.matrix.total")}</th>
            <td />
            <td className="num">{count(year.new)}</td>
            <td className="num">{count(year.disconnected)}</td>
            <td />
            <td className="num">{percent(year.churn)}</td>
          </tr>
        </tfoot>
      </table>
      {months.some((m) => m.disconnected === null) && <p className="muted widget-filters">{t("dashboards.connections.missing")}</p>}
    </>
  );
}
