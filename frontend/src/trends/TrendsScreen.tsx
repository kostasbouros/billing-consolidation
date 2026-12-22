import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { TrendChart } from "../dashboards/charts/TrendChart";
import { valueName } from "../dashboards/widgets/common";
import type { Language } from "../i18n";
import { formatNumber, formatPeriod } from "../i18n/format";
import { useRoute } from "../route";

type Point = components["schemas"]["TrendPoint"];
type Compare = components["schemas"]["CompareOut"];
type Move = components["schemas"]["CustomerMove"];

const unexplained = (gap: number | null) => gap !== null && gap > 0;

/** Every month's KPIs over time, and what changed between two months that have a run. */
export function TrendsScreen() {
  const { t } = useTranslation();
  const [points, setPoints] = useState<Point[] | "error" | null>(null);

  useEffect(() => {
    let live = true;
    api.GET("/api/v1/trends").then(
      ({ data }) => { if (live) setPoints(data ?? "error"); },
      () => { if (live) setPoints("error"); },
    );
    return () => { live = false; };
  }, []);

  return (
    <section className="analysis">
      <h1>{t("frame.nav.trends")}</h1>
      {points === null ? <p className="muted">{t("common.loading")}</p>
        : points === "error" ? <p className="error">{t("analysis.error")}</p>
        : points.length === 0 ? <p className="muted">{t("analysis.trends.noMonths")}</p>
        : <><Over points={points} /><Comparison points={points} /></>}
    </section>
  );
}

function Over({ points }: { points: Point[] }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language as Language;
  const n = (v: number | null, digits = 0) => (v === null ? "–" : formatNumber(v, digits));
  const columns: [string, (p: Point) => string][] = [
    [t("analysis.trends.matchPct"), (p) => n(p.match_pct, 1)],
    [t("analysis.col.tdDevices"), (p) => n(p.td_units)],
    [t("analysis.col.axDevices"), (p) => n(p.ax_units)],
    [t("analysis.trends.matched"), (p) => n(p.matched)],
    [t("analysis.trends.tdOnly"), (p) => n(p.td_only)],
    [t("analysis.trends.axOnly"), (p) => n(p.ax_only)],
    [t("dashboards.outcome.ended_line_still_invoiced"), (p) => n(p.ended_line_still_invoiced)],
    [t("analysis.tabs.swaps"), (p) => n(p.probable_swaps)],
    [t("analysis.trends.customersGap"), (p) => n(p.customers_gap)],
  ];
  return (
    <>
      <TrendChart label={t("analysis.trends.chart")} lineLabel={t("analysis.trends.matchPct")} lineMax={100}
        barsLabel={t("analysis.trends.tdOnly")} bars2Label={t("analysis.trends.axOnly")}
        points={points.map((p) => ({ period: p.period, line: p.match_pct, bars: p.td_only, bars2: p.ax_only }))} />
      <table className="grid" aria-label={t("analysis.trends.table")}>
        <thead><tr>
          <th scope="col">{t("analysis.device.month")}</th>
          {columns.map(([label]) => <th key={label} scope="col" className="num">{label}</th>)}
          <th scope="col">{t("analysis.trends.source")}</th>
        </tr></thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.period}>
              <th scope="row">{formatPeriod(p.period, lang)}</th>
              {columns.map(([label, value]) => <td key={label} className="num">{value(p)}</td>)}
              <td>{p.run_id === null ? t("analysis.trends.history") : t("analysis.trends.run", { id: p.run_id })}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Comparison({ points }: { points: Point[] }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language as Language;
  const [route] = useRoute();
  const withRun = points.filter((p): p is Point & { run_id: number } => p.run_id !== null)
    .sort((a, b) => a.period.localeCompare(b.period));
  // By default: the picked month (else the newest) against the month with a run before it.
  const atRoute = withRun.findIndex((p) => p.period === route.period);
  const toAt = atRoute >= 0 ? atRoute : withRun.length - 1;
  const fromAt = toAt > 0 ? toAt - 1 : Math.min(1, withRun.length - 1);
  const [to, setTo] = useState(withRun[toAt]?.period ?? "");
  const [from, setFrom] = useState(withRun[fromAt]?.period ?? "");
  const [result, setResult] = useState<Compare | "error" | null>(null);
  const run = (period: string) => withRun.find((p) => p.period === period)?.run_id;
  const toRun = run(to);
  const fromRun = run(from);

  useEffect(() => {
    if (toRun === undefined || fromRun === undefined || toRun === fromRun) return;
    let live = true;
    setResult(null);
    api.GET("/api/v1/runs/{run_id}/compare/{other_id}", { params: { path: { run_id: toRun, other_id: fromRun } } }).then(
      ({ data }) => { if (live) setResult(data ?? "error"); },
      () => { if (live) setResult("error"); },
    );
    return () => { live = false; };
  }, [toRun, fromRun]);

  if (withRun.length < 2) return <p className="muted">{t("analysis.trends.needTwo")}</p>;
  const pick = (label: string, value: string, set: (v: string) => void) => (
    <label>
      {label}{" "}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {withRun.map((p) => <option key={p.period} value={p.period}>{formatPeriod(p.period, lang)}</option>)}
      </select>
    </label>
  );
  const outcome = (o: string) => (o === "absent" ? t("analysis.trends.absent") : valueName(t, "outcome", o));
  const customer = (m: Move) => `${m.customer_key} (${t(`analysis.trends.side.${m.customer_from_ax ? "ax" : "td"}`)}): ${m.from_gap ?? "–"} → ${m.to_gap ?? "–"}`;
  const list = (id: string, label: string, moves: Move[]) => (
    <section>
      <h3 id={id}>{label}</h3>
      {moves.length === 0 ? <p className="muted">{t("analysis.trends.none")}</p>
        : <ul aria-labelledby={id}>{moves.map((m) => <li key={`${m.customer_key}|${m.customer_from_ax}`}>{customer(m)}</li>)}</ul>}
    </section>
  );

  return (
    <section aria-label={t("analysis.trends.compare")}>
      <h2>{t("analysis.trends.compare")}</h2>
      <div className="toolbar">
        {pick(t("analysis.trends.from"), from, setFrom)}
        {pick(t("analysis.trends.to"), to, setTo)}
      </div>
      {fromRun === toRun ? null : result === null ? <p className="muted">{t("common.loading")}</p>
        : result === "error" ? <p className="error">{t("analysis.error")}</p>
        : (
          <>
            <div className="sides">
              {list("cmp-fresh", t("analysis.trends.fresh"), result.customers.filter((m) => !unexplained(m.from_gap) && unexplained(m.to_gap)))}
              {list("cmp-resolved", t("analysis.trends.resolved"), result.customers.filter((m) => unexplained(m.from_gap) && !unexplained(m.to_gap)))}
            </div>
            <table className="grid" aria-label={t("analysis.trends.moves")}>
              <thead><tr>
                <th scope="col">{t("analysis.trends.before")}</th><th scope="col">{t("analysis.trends.after")}</th>
                <th scope="col" className="num">{t("analysis.col.devices")}</th>
              </tr></thead>
              <tbody>
                {result.devices.map((d) => (
                  <tr key={`${d.from_outcome}|${d.to_outcome}`}>
                    <td>{outcome(d.from_outcome)}</td><td>{outcome(d.to_outcome)}</td><td className="num">{formatNumber(d.devices)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
    </section>
  );
}
