import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { signed, type ViewProps } from "./common";

type Row = { product: string | null; td: number; ax: number; subscriptions: number; subscriptions_49: number; subscriptions_41: number };

/** Per product: devices on the 3DT invoice, AX connections (Job Numbers) and subscriptions (lines). */
export function ConnectionsByProduct({ data }: ViewProps) {
  const { t } = useTranslation();
  const total = data.total as Row;
  const cells = (r: Row) => (
    <>
      <td className="num">{formatNumber(r.td)}</td>
      <td className="num">{formatNumber(r.ax)}</td>
      <td className="num">{signed(r.ax - r.td, (n) => formatNumber(n))}</td>
      <td className="num">{formatNumber(r.subscriptions)}</td>
      <td className="num">{formatNumber(r.subscriptions_49)}</td>
      <td className="num">{formatNumber(r.subscriptions_41)}</td>
    </>
  );
  return (
    <>
      <h3>{t("dashboards.widget.connections_by_product")}</h3>
      <p className="muted widget-filters">{t("dashboards.connections.productNote")}</p>
      <table className="widget-table" aria-label={t("dashboards.widget.connections_by_product")}>
        <thead>
          <tr>
            <th scope="col">{t("dashboards.dimension.product")}</th>
            {["td", "ax", "difference", "subscriptions", "sheet49", "sheet41"].map((k) => (
              <th key={k} scope="col" className="num">{t(`dashboards.connections.${k}`)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {(data.products as Row[]).map((r) => (
            <tr key={r.product ?? ""}><th scope="row">{r.product ?? t("dashboards.connections.noProduct")}</th>{cells(r)}</tr>
          ))}
        </tbody>
        <tfoot><tr><th scope="row">{t("dashboards.matrix.total")}</th>{cells(total)}</tr></tfoot>
      </table>
    </>
  );
}
