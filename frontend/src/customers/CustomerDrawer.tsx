import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { Drawer } from "../analysis/Drawer";
import { PAGE, paged } from "../analysis/fetch";
import { useStatusText } from "../analysis/ListView";
import { SortableTable } from "../analysis/SortableTable";
import { hasId, useLoadAll, type PageAnswer } from "../analysis/table";
import { LEFT_OUT } from "../dashboards/widgets/OutcomeBar";
import { deviceColumns } from "../devices/DeviceGrid";
import type { Device } from "../devices/pages";
import { useCategories } from "../rules/categories";
import { buildRoute } from "../route";
import type { Customer } from "./CustomersScreen";

/** How a customer row is named: an AX customer by its name and billing code, else by its 3DT company. */
export const customerLabel = (c: Customer) =>
  c.customer_from_ax && c.customer_name !== c.customer_key ? `${c.customer_name} (${c.customer_key})` : c.customer_name;

/** One customer row: its figures and its devices. A key can be listed twice (from AX and from the
 * invoice side), so only the devices on this row's side are kept, and the count matches the row. Devices in no
 * figure are left out for the same reason; Devices lists them. */
export function CustomerDrawer({ customer: c, runId, period, onClose }: {
  customer: Customer; runId: number; period?: string; onClose: () => void;
}) {
  const { t } = useTranslation();
  const own = useCategories();
  const [device, setDevice] = useState("");
  const page = async (cursor: string | undefined): Promise<PageAnswer<Device>> => {
    const answer = await paged(api.GET("/api/v1/runs/{run_id}/devices", {
      params: { path: { run_id: runId }, query: { customer: c.customer_key, cursor, limit: PAGE } },
    }));
    return "failed" in answer ? answer : { ...answer, items: answer.items.filter((d) => d.customer_from_ax === c.customer_from_ax && d.outcome !== LEFT_OUT) };
  };
  const { rows, status } = useLoadAll(`${runId}|${c.customer_key}|${c.customer_from_ax}`, page);
  const message = useStatusText(status);
  const shown = (rows ?? []).filter((d) => hasId(d.device_key, device));
  const devices = `#${buildRoute({ screen: "devices", period, run: runId, filters: { customer: c.customer_key } })}`;

  return (
    <Drawer title={t("analysis.customer.title", { key: customerLabel(c) })} onClose={onClose}>
      <dl className="figures">
        <div><dt>{t("analysis.col.fromAx")}</dt><dd>{t(c.customer_from_ax ? "common.yes" : "common.no")}</dd></div>
        <div><dt>{t("analysis.col.tdDevices")}</dt><dd>{c.td_devices}</dd></div>
        <div><dt>{t("analysis.col.axDevices")}</dt><dd>{c.ax_devices}</dd></div>
        <div><dt>{t("analysis.col.gap")}</dt><dd>{c.gap}</dd></div>
        <div><dt>{t("analysis.col.flag")}</dt><dd>{t(`analysis.flag.${c.flag}`)}</dd></div>
      </dl>
      <p><a href={devices}>{t("analysis.customer.openInDevices")}</a></p>
      {message ? <p className={status === "error" ? "error" : "muted"}>{message}</p> : (
        <>
          <h3>{t("analysis.customer.devices", { count: rows!.length })}</h3>
          <div className="toolbar">
            <label>
              {t("analysis.col.device")}{" "}
              <input type="search" value={device} onChange={(e) => setDevice(e.target.value)} />
            </label>
          </div>
          {shown.length === 0 ? <p className="muted">{t("analysis.empty")}</p>
            : <SortableTable columns={deviceColumns(t, own)} rows={shown} rowKey={(d) => d.device_key}
                caption={t("analysis.customer.list", { key: customerLabel(c) })} />}
        </>
      )}
    </Drawer>
  );
}
