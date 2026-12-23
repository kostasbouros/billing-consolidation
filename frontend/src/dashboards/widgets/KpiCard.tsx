import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { FilterLine, MaybeLink, signed, useDrill, type ViewProps } from "./common";
import { TeamKpiCard } from "./TeamKpiCard";

/** A count of the first set. The server marks the KPIs whose change is better or worse. */
export function KpiCard(props: ViewProps) {
  return props.data.better ? <TeamKpiCard {...props} /> : <PlainKpiCard {...props} />;
}

function PlainKpiCard({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const kpi = String(widget.config?.kpi);
  const value = Number(data.value);
  const previous = data.previous as number | null | undefined;
  const percent = data.percent as number | null | undefined;
  const previousPercent = data.previous_percent as number | null | undefined;
  const href = useDrill(widget, period, run)();
  const change = typeof previous === "number" ? signed(value - previous, (n) => formatNumber(n)) : null;
  const points = typeof percent === "number" && typeof previousPercent === "number"
    ? signed(Math.round((percent - previousPercent) * 100) / 100, (n) => formatNumber(n, 2)) : null;
  return (
    <div className="kpi-card">
      <h3><MaybeLink href={href}>{t(`dashboards.kpi.${kpi}`)}</MaybeLink></h3>
      <FilterLine widget={widget} />
      <p className="kpi-value num">{formatNumber(value)}</p>
      {typeof percent === "number" && (
        <p className="muted">{t("dashboards.kpiCard.percent", { percent: formatNumber(percent, 2) })}</p>
      )}
      {change !== null && (
        <p className="muted">
          {points === null ? t("dashboards.kpiCard.change", { change })
            : t("dashboards.kpiCard.changePoints", { change, points })}
        </p>
      )}
    </div>
  );
}
