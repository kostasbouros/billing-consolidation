import { useTranslation } from "react-i18next";
import { FilterLine, MaybeLink, useDrill, type ViewProps } from "./common";

type Device = { device_key: string; outcome: string; customer_key: string; ax_billing_customer_name: string | null };

export function DeviceList({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const all = useDrill(widget, period, run)();
  const devices = (data.devices ?? []) as Device[];
  return (
    <>
      <h3>{t("dashboards.widget.device_list")}</h3>
      <FilterLine widget={widget} />
      {devices.length === 0 ? <p className="muted">{t("dashboards.chart.noDevices")}</p> : (
        <table className="widget-table">
          <thead>
            <tr>
              <th scope="col">{t("dashboards.devices.key")}</th>
              <th scope="col">{t("dashboards.dimension.outcome")}</th>
              <th scope="col">{t("dashboards.dimension.customer")}</th>
            </tr>
          </thead>
          <tbody>
            {devices.map((d) => (
              <tr key={d.device_key}>
                <td className="mono">{d.device_key}</td>
                <td>{t(`dashboards.outcome.${d.outcome}`)}</td>
                <td>{d.ax_billing_customer_name ?? d.customer_key}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p><MaybeLink href={all}>{t("dashboards.devices.all")}</MaybeLink></p>
    </>
  );
}
