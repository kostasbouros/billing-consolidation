import { useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { SortHeads, useSort } from "../../analysis/sorting";
import type { Column } from "../../analysis/table";
import { typedValue } from "../../devices/typed";
import { FilterLine, MaybeLink, useDrill, type ViewProps } from "./common";

const NONE: Device[] = [];

type Device = { device_key: string; outcome: string; customer_key: string; ax_billing_customer_name: string | null };

export function DeviceList({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const drill = useDrill(widget, period, run);
  const all = drill();
  const [device, setDevice] = useState("");
  const columns = useMemo((): Column<Device>[] => [
    { key: "device", label: t("dashboards.devices.key"), value: (d) => d.device_key },
    { key: "outcome", label: t("dashboards.dimension.outcome"), value: (d) => t(`dashboards.outcome.${d.outcome}`) },
    { key: "customer", label: t("dashboards.dimension.customer"), value: (d) => d.ax_billing_customer_name ?? d.customer_key },
  ], [t]);
  const { shown: devices, sort, sortBy } = useSort((data.devices as Device[] | undefined) ?? NONE, columns);
  // The widget holds its first devices only, so the search is made in Devices, which has them all.
  function search(e: FormEvent) {
    e.preventDefault();
    const href = device.trim() && drill({ device: typedValue(device) });
    if (href) window.location.hash = href;
  }

  return (
    <>
      <h3>{t("dashboards.widget.device_list")}</h3>
      <FilterLine widget={widget} />
      <form className="widget-search" onSubmit={search}>
        <input type="search" aria-label={t("dashboards.devices.key")} placeholder={t("dashboards.devices.search")}
          value={device} onChange={(e) => setDevice(e.target.value)} />
      </form>
      {devices.length === 0 ? <p className="muted">{t("dashboards.chart.noDevices")}</p> : (
        <table className="widget-table">
          <thead>
            <tr>
              <SortHeads columns={columns} sort={sort} sortBy={sortBy} />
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
