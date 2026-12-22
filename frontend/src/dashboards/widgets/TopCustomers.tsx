import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { FilterLine, MaybeLink, signed, useDrill, type ViewProps } from "./common";

type Row = { customer_key: string; name: string | null; td_devices: number; ax_devices: number; gap: number };

export function TopCustomers({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const drill = useDrill(widget, period, run);
  const rows = (data.customers ?? []) as Row[];
  return (
    <>
      <h3>{t("dashboards.widget.top_customers_by_gap")}</h3>
      <FilterLine widget={widget} />
      {rows.length === 0 ? <p className="muted">{t("dashboards.chart.noDevices")}</p> : (
        <table className="widget-table">
          <thead>
            <tr>
              <th scope="col">{t("dashboards.customers.customer")}</th>
              <th scope="col" className="num">{t("dashboards.customers.td")}</th>
              <th scope="col" className="num">{t("dashboards.customers.ax")}</th>
              <th scope="col" className="num">{t("dashboards.customers.gap")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.customer_key}>
                <th scope="row"><MaybeLink href={drill({ customer: r.customer_key })}>{r.name ?? r.customer_key}</MaybeLink></th>
                <td className="num">{formatNumber(r.td_devices)}</td>
                <td className="num">{formatNumber(r.ax_devices)}</td>
                <td className="num">{signed(r.gap, (n) => formatNumber(n))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
