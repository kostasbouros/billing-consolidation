import type { TFunction } from "i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { valueName } from "../dashboards/widgets/common";
import { OUTCOMES } from "../dashboards/widgets/OutcomeBar";
import { PAGE, paged, whole } from "../analysis/fetch";
import type { Listed } from "../dashboards/listed";
import type { ListSpec } from "../analysis/ListView";
import type { Column } from "../analysis/table";
import { formatDate } from "../i18n/format";

type S = components["schemas"];
type Product = S["ProductOut"];
type Service = S["ServiceOut"];
type Unexplained = S["UnexplainedOut"];
type Finding = S["FindingOut"];
type Overdue = S["OverdueOut"];
type Device = S["DeviceOut"];

export const TAB_IDS = ["products", "services", "unexplained", "active-units", "overdue", "swaps"] as const;
export type TabId = (typeof TAB_IDS)[number];

export const FINDINGS = [
  "g4s_internal", "routes", "template", "standby", "once", "vehicle_billed_other_serial",
  "vehicle_billed_no_serial", "ax_line_not_charged", "own_category", "not_invoiced_anywhere",
] as const;
export const KINDS = ["overdue", "no_last_invoice_date", "unknown_frequency"] as const;

function outcomeColumns<T extends { outcomes: Record<string, number> }>(t: TFunction): Column<T>[] {
  return OUTCOMES.map((o) => ({ key: o, label: t(`dashboards.outcome.${o}`), value: (r: T) => r.outcomes[o] ?? 0, numeric: true }));
}

/** What each tab lists, how it loads, which filter the server applies and how it exports. */
export function tabSpec(id: TabId, t: TFunction, runId: number, { category, distributor }: Listed): ListSpec<never> {
  const path = { run_id: runId };
  const caption = t(`analysis.tabs.${id}`);
  const devices = { key: "devices", label: t("analysis.col.devices"), numeric: true };
  switch (id) {
    case "products": return spec<Product>({
      caption, rowKey: (r) => `p:${r.product_info ?? ""}`,
      columns: [{ key: "product", label: t("dashboards.dimension.product"), value: (r) => r.product_info || t("analysis.noProduct") },
        { ...devices, value: (r) => r.devices }, ...outcomeColumns<Product>(t)],
      load: () => ({ key: `${runId}|products`, page: () => whole(api.GET("/api/v1/runs/{run_id}/products", { params: { path } })) }),
      exportAs: { format: "xlsx", view: null },
    });
    case "services": return spec<Service>({
      caption, rowKey: (r) => `s:${r.service ?? ""}`,
      columns: [{ key: "service", label: t("dashboards.dimension.service"), value: (r) => r.service || t("analysis.noService") },
        { ...devices, value: (r) => r.devices }, ...outcomeColumns<Service>(t)],
      load: () => ({ key: `${runId}|services`, page: () => whole(api.GET("/api/v1/runs/{run_id}/services", { params: { path } })) }),
      exportAs: { format: "xlsx", view: null },
    });
    case "unexplained": return spec<Unexplained>({
      caption, rowKey: (r) => `${r.unexplained_group ?? ""}|${r.unit_status}`,
      columns: [
        { key: "group", label: t("analysis.col.group"), value: (r) => (r.unexplained_group ? t(`dashboards.matrix.${r.unexplained_group}`) : null) },
        { key: "unit_status", label: t("dashboards.dimension.unit_status"), value: (r) => valueName(t, "unit_status", r.unit_status) },
        { ...devices, value: (r) => r.devices }],
      load: () => ({ key: `${runId}|unexplained`, page: () => whole(api.GET("/api/v1/runs/{run_id}/unexplained", { params: { path } })) }),
      exportAs: { format: "csv", view: "unexplained" },
    });
    case "active-units": return spec<Finding>({
      caption, rowKey: (r) => `${r.device_key}|${r.finding}`,
      columns: [
        { key: "device", label: t("analysis.col.device"), value: (r) => r.device_key, id: true },
        { key: "finding", label: t("analysis.col.finding"), value: (r) => t(`analysis.finding.${r.finding}`) + (r.category ? `: ${category.name(r.category)}` : "") },
        { key: "company", label: t("dashboards.dimension.company"), value: (r) => r.company },
        { key: "unit", label: t("analysis.col.unitName"), value: (r) => r.unit_name },
        { key: "type", label: t("analysis.col.productType"), value: (r) => r.product_type },
        ...(distributor.known.length ? [{ key: "distributor", label: t("dashboards.dimension.distributor"), value: (r: Finding) => distributor.name(r.distributor_id) }] : [])],
      load: (f) => ({ key: `${runId}|active|${f}`, page: (cursor) => paged(api.GET("/api/v1/runs/{run_id}/active-findings", {
        params: { path, query: { finding: (f || undefined) as (typeof FINDINGS)[number] | undefined, cursor, limit: PAGE } } })) }),
      serverFilter: { label: t("analysis.col.finding"), values: FINDINGS, name: (v) => t(`analysis.finding.${v}`) },
      exportAs: { format: "csv", view: "active-findings" },
      kpiList: { filter: "not_invoiced_anywhere", name: "active_not_billed" },
    });
    case "overdue": return spec<Overdue>({
      caption, rowKey: (r) => `${r.ax_line_id ?? ""}|${r.agreement ?? ""}|${r.line_no ?? ""}|${r.kind}`,
      columns: [
        { key: "entity", label: t("analysis.col.entity"), value: (r) => r.ax_entity },
        { key: "agreement", label: t("analysis.col.agreement"), value: (r) => r.agreement },
        { key: "line", label: t("analysis.col.line"), value: (r) => r.line_no },
        { key: "kind", label: t("analysis.col.kind"), value: (r) => t(`analysis.kind.${r.kind}`) },
        { key: "due", label: t("analysis.col.due"), value: (r) => r.due, text: (r) => (r.due ? formatDate(r.due) : "") }],
      load: (f) => ({ key: `${runId}|overdue|${f}`, page: (cursor) => paged(api.GET("/api/v1/runs/{run_id}/overdue", {
        params: { path, query: { kind: (f || undefined) as (typeof KINDS)[number] | undefined, cursor, limit: PAGE } } })) }),
      serverFilter: { label: t("analysis.col.kind"), values: KINDS, name: (v) => t(`analysis.kind.${v}`) },
      exportAs: { format: "csv", view: "overdue" },
      kpiList: { filter: "overdue", name: "overdue_lines" },
    });
    case "swaps": return spec<Device>({
      caption, rowKey: (r) => r.device_key,
      columns: [
        { key: "device", label: t("analysis.col.device"), value: (r) => r.device_key, id: true },
        { key: "outcome", label: t("dashboards.dimension.outcome"), value: (r) => valueName(t, "outcome", r.outcome) },
        { key: "customer", label: t("dashboards.dimension.customer"), value: (r) => r.customer_key },
        { key: "company", label: t("dashboards.dimension.company"), value: (r) => r.td_company ?? null },
        { key: "vehicle", label: t("analysis.col.vehicle"), value: (r) => r.ax_vehicle ?? null },
        { key: "unit_status", label: t("dashboards.dimension.unit_status"), value: (r) => (r.unit_status ? valueName(t, "unit_status", r.unit_status) : null) }],
      load: () => ({ key: `${runId}|swaps`, page: (cursor) => paged(api.GET("/api/v1/runs/{run_id}/devices", {
        params: { path, query: { probable_swap: true, cursor, limit: PAGE } } })) }),
      exportAs: { format: "xlsx", view: null },
    });
  }
}

/** Each tab has its own row type; the list view only passes rows back to the spec's own functions. */
function spec<T>(s: ListSpec<T>): ListSpec<never> {
  return s as unknown as ListSpec<never>;
}
