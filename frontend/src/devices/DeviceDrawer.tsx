import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { Drawer } from "../analysis/Drawer";
import { valueName } from "../dashboards/widgets/common";
import { LEFT_OUT } from "../dashboards/widgets/OutcomeBar";
import { useListed } from "../dashboards/listed";
import type { Language } from "../i18n";
import { formatDate, formatPeriod } from "../i18n/format";
import { markText } from "./DeviceGrid";
import type { Device } from "./pages";

type History = components["schemas"]["HistoryOut"];

/** One device: what the 3DT invoice says, what AX says, the unit listing, then its months. */
export function DeviceDrawer({ device: d, onClose }: { device: Device; onClose: () => void }) {
  const { t } = useTranslation();
  const { category, distributor } = useListed();
  return (
    <Drawer title={t("analysis.device.title", { key: d.device_key })} onClose={onClose}>
      <p>
        {valueName(t, "outcome", d.outcome)} · {t("dashboards.dimension.customer")}: {d.customer_name === d.customer_key ? d.customer_key : `${d.customer_name} (${d.customer_key})`}
        {d.probable_swap && ` · ${t("analysis.device.swap")}`}
      </p>
      {d.category && <p>{t("dashboards.dimension.category")}: {category.name(d.category)}</p>}
      {distributor.known.length > 0 && <p>{t("dashboards.dimension.distributor")}: {distributor.name(d.distributor_id)}</p>}
      {d.review_reason && <p>{t("analysis.device.review")}: {t(`analysis.reason.${d.review_reason}`, { defaultValue: d.review_reason })}</p>}
      {d.outcome === LEFT_OUT && <p>{t("analysis.device.leftOut")}</p>}
      <DeviceFacts device={d} />
      <DeviceMark device={d} />
      <DeviceHistory deviceKey={d.device_key} />
      <DeviceCase deviceKey={d.device_key} />
    </Drawer>
  );
}

/** What each file says about the device: the 3DT invoice, AX and the unit listing. */
export function DeviceFacts({ device: d }: { device: Device }) {
  const { t } = useTranslation();
  const yes = (b: boolean) => t(b ? "common.yes" : "common.no");
  const list = (xs: string[]) => xs.join(", ");
  return (
    <>
      <div className="sides">
        <Side title={t("analysis.device.td")} rows={[
          [t("analysis.device.onInvoice"), yes(d.on_invoice)],
          [t("dashboards.dimension.region"), d.td_region ? valueName(t, "region", d.td_region) : null],
          [t("dashboards.dimension.company"), d.td_company],
          [t("analysis.col.unitName"), d.td_unit_name],
          [t("analysis.device.services"), list(d.td_services)],
          [t("analysis.device.invoiceNo"), d.td_invoice_no],
        ]} />
        <Side title={t("analysis.device.ax")} rows={[
          [t("analysis.device.onAx"), !d.on_ax && d.review_reason === "ax_line_not_charged" ? t("analysis.device.notCharged") : yes(d.on_ax)],
          [t("analysis.device.billingCode"), d.ax_billing_customer_code],
          [t("analysis.device.billingName"), d.ax_billing_customer_name],
          [t("analysis.col.vehicle"), d.ax_vehicle],
          [t("analysis.device.entities"), list(d.ax_entities)],
          [t("analysis.device.products"), list(d.ax_products)],
        ]} />
      </div>
      <Side title={t("analysis.device.unit")} rows={[
        [t("dashboards.dimension.unit_status"), d.unit_status ? valueName(t, "unit_status", d.unit_status) : null],
        [t("analysis.device.lastData"), d.last_data_days ?? null],
        [t("dashboards.dimension.product"), d.product_info],
        [t("analysis.device.model"), d.unit_model],
        [t("analysis.device.sim"), d.sim],
        [t("analysis.device.created"), d.created_date ? formatDate(d.created_date) : null],
      ]} />
    </>
  );
}

/** What a person set by hand, by whom, and whether AX says otherwise. */
function DeviceMark({ device: d }: { device: Device }) {
  const { t } = useTranslation();
  const mark = d.mark;
  if (!mark) return null;
  const same = (a: string, b: string) => a.replace(/\s+/g, " ").trim().toUpperCase() === b.replace(/\s+/g, " ").trim().toUpperCase();
  const differs = mark.product && d.ax_products.length > 0 && !d.ax_products.some((p) => same(p, mark.product!));
  return (
    <section aria-label={t("analysis.mark.title")}>
      <h3>{t("analysis.mark.title")}</h3>
      <p>{markText(t, d)}{mark.by && ` · ${mark.by}`} · {formatDate(mark.at)}</p>
      {mark.note && <p>{mark.note}</p>}
      {differs && <p className="error">{t("analysis.mark.differs", { ax: d.ax_products.join(", ") })}</p>}
    </section>
  );
}

function Side({ title, rows }: { title: string; rows: [string, ReactNode][] }) {
  return (
    <section aria-label={title} className="side">
      <h3>{title}</h3>
      <dl>
        {rows.map(([k, v]) => (
          <div key={k}><dt>{k}</dt><dd>{v === null || v === undefined || v === "" ? "—" : v}</dd></div>
        ))}
      </dl>
    </section>
  );
}

function DeviceHistory({ deviceKey }: { deviceKey: string }) {
  const { t, i18n } = useTranslation();
  const [rows, setRows] = useState<History[] | "error" | null>(null);

  useEffect(() => {
    let live = true;
    setRows(null);
    api.GET("/api/v1/devices/{key}/history", { params: { path: { key: deviceKey } } }).then(
      ({ data }) => { if (live) setRows(Array.isArray(data) ? [...data].sort((a, b) => b.period.localeCompare(a.period)) : "error"); },
      () => { if (live) setRows("error"); },
    );
    return () => { live = false; };
  }, [deviceKey]);

  return (
    <section aria-label={t("analysis.device.history")}>
      <h3>{t("analysis.device.history")}</h3>
      {rows === null ? <p className="muted">{t("common.loading")}</p>
        : rows === "error" ? <p className="error">{t("analysis.error")}</p>
        : rows.length === 0 ? <p className="muted">{t("analysis.device.noHistory")}</p>
        : (
          <table className="grid" aria-label={t("analysis.device.history")}>
            <thead><tr>
              <th scope="col">{t("analysis.device.month")}</th>
              <th scope="col">{t("dashboards.dimension.outcome")}</th>
              <th scope="col">{t("dashboards.dimension.customer")}</th>
              <th scope="col">{t("dashboards.dimension.unit_status")}</th>
            </tr></thead>
            <tbody>
              {rows.map((h) => (
                <tr key={h.run_id}>
                  <td>{formatPeriod(h.period, i18n.language as Language)}</td>
                  <td>{valueName(t, "outcome", h.outcome)}</td>
                  <td>{h.customer_key}</td>
                  <td>{h.unit_status ? valueName(t, "unit_status", h.unit_status) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
    </section>
  );
}

/** The device's live review case, if it has one and the user may read cases (Phase 7). */
function DeviceCase({ deviceKey }: { deviceKey: string }) {
  const { t } = useTranslation();
  const [live, setLive] = useState<components["schemas"]["CaseOut"] | null>(null);

  useEffect(() => {
    let current = true;
    setLive(null);
    api.GET("/api/v1/cases", { params: { query: { subject_type: "device", subject_key: deviceKey } } }).then(
      ({ data }) => {
        const found = data?.items.find((c) => c.state === "open" || c.state === "investigating");
        if (current) setLive(found ?? null);
      },
      () => undefined, // no case link is shown; the rest of the drawer still works
    );
    return () => { current = false; };
  }, [deviceKey]);

  if (!live) return null;
  return (
    <p>
      <a href={`#/cases/${live.id}`}>{t("cases.deviceCase")}: {t(`cases.states.${live.state}`)}</a>
    </p>
  );
}
