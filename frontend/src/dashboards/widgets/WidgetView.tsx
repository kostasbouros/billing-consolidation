import type { ComponentType } from "react";
import { useTranslation } from "react-i18next";
import type { Widget, WidgetDataError, WidgetResult } from "../api";
import { widgetName, type ViewProps } from "./common";
import { ConnectionsByMonth } from "./ConnectionsByMonth";
import { ConnectionsByProduct } from "./ConnectionsByProduct";
import { DeviceList } from "./DeviceList";
import { ImportStatus } from "./ImportStatus";
import { KpiCard } from "./KpiCard";
import { MeasureWidget } from "./MeasureWidget";
import { OutcomeBar } from "./OutcomeBar";
import { TopCustomers } from "./TopCustomers";
import { Trend } from "./Trend";
import { UnexplainedMatrix } from "./UnexplainedMatrix";

const VIEWS: Record<string, ComponentType<ViewProps>> = {
  kpi_card: KpiCard,
  outcome_bar: OutcomeBar,
  trend_12m: Trend,
  top_customers_by_gap: TopCustomers,
  unexplained_matrix: UnexplainedMatrix,
  import_status: ImportStatus,
  device_list: DeviceList,
  connections_by_product: ConnectionsByProduct,
  connections_b2b: ConnectionsByMonth,
  connections_b2c: ConnectionsByMonth,
  measure: MeasureWidget,
};

/** One widget: its view with its data, or why there is none. A type this web app doesn't know
 * is shown as retired, like one the server retired. With `missing` (no run, no results, no
 * answer) the screen says why once at the top; each widget just says it has no data. While
 * `refreshing`, `widget` and `result` are the earlier ones, shown dimmed until the new answer. */
export function WidgetView({ widget, result, missing, period, run, permissions, refreshing, onRetry, onMore }: {
  widget: Widget; result?: WidgetResult; missing?: WidgetDataError; period?: string; run?: number; permissions?: string[];
  refreshing?: boolean; onRetry?: () => void; onMore?: () => void;
}) {
  const { t } = useTranslation();
  const View = VIEWS[widget.type];
  if (!View || result?.status === "retired") return <p className="muted">{t("dashboards.widget.retired")}</p>;
  if (result?.status === "invalid") {
    const { measure, break_down_by: split } = (widget.config ?? {}) as Record<string, string | undefined>;
    return (
      <>
        <h3>{widgetName(t, widget)}</h3>
        <p className="error">{result.reason ? t(`dashboards.reason.${result.reason}`, {
          measure: t(`dashboards.kpi.${measure}`), dimension: split ? t(`dashboards.dimension.${split}`) : "",
        }) : t("dashboards.widget.invalid")}</p>
      </>
    );
  }
  if (result?.status === "error") {
    return (
      <>
        <h3>{widgetName(t, widget)}</h3>
        <p className="error" role="alert">{t("dashboards.widget.failed")}</p>
        <button type="button" className="secondary" onClick={onRetry}
          aria-label={`${t("analysis.retry")}: ${widgetName(t, widget)}`}>{t("analysis.retry")}</button>
      </>
    );
  }
  if (!result?.data) return <p className="muted">{missing ? t("dashboards.widget.noData") : t("common.loading")}</p>;
  const view = <View widget={widget} data={result.data} period={period} run={run} permissions={permissions} onMore={onMore} />;
  return refreshing ? (
    <div className="refreshing" aria-busy="true"><p role="status" className="sr-only">{t("dashboards.measured.updating")}</p>{view}</div>
  ) : view;
}
