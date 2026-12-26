import type { TFunction } from "i18next";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { PAGE, paged } from "../analysis/fetch";
import { ListView, type ListSpec } from "../analysis/ListView";
import { useDistributorNames } from "../imports/DistributorNames";
import { OUTCOMES } from "../dashboards/widgets/OutcomeBar";
import { useRoute } from "../route";
import { CustomerDrawer } from "./CustomerDrawer";

type Me = components["schemas"]["Me"];
export type Customer = components["schemas"]["CustomerOut"];

export const FLAGS = [
  "ok", "routes", "template", "standby", "once", "matched_vehicle", "own_category",
  "3dt_bills_more", "ax_bills_more", "same_count_different_units",
  "with_gap", // any of the last three
] as const;

const NONE = "none";

function customersSpec(t: TFunction, runId: number, distributor: ReturnType<typeof useDistributorNames>, onOpen: (c: Customer) => void): ListSpec<Customer> {
  const n = (key: string, label: string, value: (c: Customer) => number) => ({ key, label, value, numeric: true });
  const some = distributor.known.length > 0;
  const label = t("dashboards.dimension.distributor");
  return {
    caption: t("frame.nav.customers"),
    rowKey: (c) => `${c.customer_key}|${c.customer_from_ax}`,
    columns: [
      { key: "customer", label: t("dashboards.dimension.customer"), value: (c) => c.customer_name },
      { key: "ax_code", label: t("analysis.col.axCode"), value: (c) => (c.customer_from_ax ? c.customer_key : "") },
      { key: "from_ax", label: t("analysis.col.fromAx"), value: (c) => t(c.customer_from_ax ? "common.yes" : "common.no") },
      ...(some ? [{ key: "distributor", label, value: (c: Customer) => c.distributors.map((id) => distributor.name(id)).sort().join(", ") || distributor.name(null) }] : []),
      n("td", t("analysis.col.tdDevices"), (c) => c.td_devices),
      n("ax", t("analysis.col.axDevices"), (c) => c.ax_devices),
      n("gap", t("analysis.col.gap"), (c) => c.gap),
      { key: "flag", label: t("analysis.col.flag"), value: (c) => t(`analysis.flag.${c.flag}`) },
      ...OUTCOMES.map((o) => n(o, t(`dashboards.outcome.${o}`), (c) => c.outcomes[o] ?? 0)),
    ],
    load: (flag) => ({
      key: `${runId}|customers|${flag}`,
      page: (cursor) => paged(api.GET("/api/v1/runs/{run_id}/customers", {
        params: { path: { run_id: runId }, query: { flag: (flag || undefined) as (typeof FLAGS)[number] | undefined, cursor, limit: PAGE } },
      })),
    }),
    serverFilter: { label: t("analysis.col.flag"), values: FLAGS, name: (v) => t(`analysis.flag.${v}`) },
    choice: some ? {
      label, values: [...distributor.choices(null), { key: NONE, label: distributor.name(null) }],
      keep: (c, key) => (key === NONE ? c.distributors.length === 0 : c.distributors.includes(Number(key))),
    } : undefined,
    exportAs: { format: "csv", view: "customers" },
    kpiList: { filter: "with_gap", name: "customers_gap" },
    onOpen,
    // The largest gap first, whichever side bills more, as the dashboard's customer list does.
    firstOrder: (a, b) => Math.abs(b.gap) - Math.abs(a.gap),
  };
}

/** The month's customers, one row per customer and side, and a drawer with a row's devices. */
export function CustomersScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [route] = useRoute();
  const distributor = useDistributorNames();
  // The open row belongs to the run it was opened in; another month closes it.
  const [opened, setOpened] = useState<{ run: number; row: Customer } | null>(null);
  const open = opened && opened.run === route.run ? opened.row : null;

  return (
    <section className="analysis">
      <h1>{t("frame.nav.customers")}</h1>
      {route.run === undefined ? <p className="muted">{t("dashboards.screen.noRun")}</p> : (
        <>
          <ListView key={`${route.run}|${route.list ?? ""}`} first={route.list === "customers_gap" ? "with_gap" : ""} me={me} runId={route.run} spec={customersSpec(t, route.run, distributor, (row) => setOpened({ run: route.run!, row }))} />
          {open && <CustomerDrawer customer={open} runId={route.run} period={route.period} onClose={() => setOpened(null)} />}
        </>
      )}
    </section>
  );
}
