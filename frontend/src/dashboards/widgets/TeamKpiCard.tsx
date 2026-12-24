import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { kpiList, listHref } from "../drill";
import { FilterLine, MaybeLink, signed, type ViewProps } from "./common";

/** The KPIs that say whether a change is for the better: the team KPIs and "active, not billed".
 * The title opens the list the number counts; a dash means there is no published month to
 * compare with. */
export function TeamKpiCard({ widget, data, period, run, permissions = [] }: ViewProps) {
  const { t } = useTranslation();
  const kpi = String(widget.config?.kpi);
  const number = (key: string) => (typeof data[key] === "number" ? (data[key] as number) : null);
  const value = number("value");
  const previous = number("previous");
  const percent = kpi === "match_pct";
  const write = (n: number) => formatNumber(n, percent ? 2 : 0);
  const cases = kpi === "open_cases";
  const linked = !cases || permissions.includes("cases:read");
  const list = kpiList(kpi);
  const side = (key: "resolved" | "overdue") => {
    const n = number(key);
    const text = n === null ? "—" : t(`dashboards.kpiCard.${key}`, { count: n, n: formatNumber(n) });
    const to = key === "resolved" ? "resolved_unexplained" : "overdue_cases";
    return <p><MaybeLink href={n !== null && linked ? listHref(to, widget, period, run) : null}>{text}</MaybeLink></p>;
  };

  return (
    <div className="kpi-card">
      <h3>
        <MaybeLink href={value !== null && linked && list ? listHref(list, widget, period, run) : null}>{t(`dashboards.kpi.${kpi}`)}</MaybeLink>
      </h3>
      <FilterLine widget={widget} />
      <p className="kpi-value num">{value === null ? "—" : `${write(value)}${percent ? "%" : ""}`}</p>
      {percent && number("unmatched") !== null && (
        <p className="muted">{t("dashboards.kpiCard.unmatched", { count: number("unmatched")!, n: formatNumber(number("unmatched")!) })}</p>
      )}
      {kpi === "new_unexplained" && side("resolved")}
      {kpi === "silent_unexplained" && <p className="muted">{t("dashboards.kpiCard.silent", { days: formatNumber(number("days") ?? 0) })}</p>}
      {kpi === "customers_gap" && <p className="muted">{t("dashboards.kpiCard.ofCustomers", { n: formatNumber(number("total") ?? 0) })}</p>}
      {cases ? <>{side("overdue")}<p className="muted">{t("dashboards.kpiCard.today")}</p></>
        : <Change now={value} before={previous} better={String(data.better)} write={write} points={percent} />}
    </div>
  );
}

/** The change from the previous published month, and whether it is for the better where the
 * measure has a better direction. */
export function Change({ now, before, better, write, points }: {
  now: number | null; before: number | null; better: string | null; write: (n: number) => string; points: boolean;
}) {
  const { t } = useTranslation();
  if (now === null || before === null) return <p className="muted">{t("dashboards.kpiCard.noChange")}</p>;
  const by = Math.round((now - before) * 100) / 100;
  if (by === 0) return <p className="muted">{t("dashboards.kpiCard.same")}</p>;
  const verdict = !better ? "" : by > 0 === (better === "higher") ? "better" : "worse";
  return (
    <p className={`change ${verdict}`}>
      {t(points ? "dashboards.kpiCard.teamPoints" : "dashboards.kpiCard.teamChange", { change: signed(by, write) })}
      {verdict && <>{" · "}<strong>{t(`dashboards.kpiCard.${verdict}`)}</strong></>}
    </p>
  );
}
