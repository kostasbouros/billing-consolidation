import { useTranslation } from "react-i18next";
import { matchedOf } from "../../trends/matched";
import { TrendChart } from "../charts/TrendChart";
import type { ViewProps } from "./common";

type Point = { period: string; matched: number | null; name_matched?: number | null; td_only: number | null };

export function Trend({ data }: ViewProps) {
  const { t } = useTranslation();
  const points = ((data.points ?? []) as Point[]).map((p) => ({ period: p.period, line: matchedOf(p), bars: p.td_only }));
  return (
    <div className="trend-widget">
      <h3>{t("dashboards.widget.trend_12m")}</h3>
      <TrendChart label={t("dashboards.widget.trend_12m")} lineLabel={t("dashboards.trend.matched")}
        barsLabel={t("dashboards.trend.tdOnly")} points={points} />
    </div>
  );
}
