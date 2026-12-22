import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod } from "../../i18n/format";

export type TrendPoint = { period: string; line: number | null; bars: number | null };

const W = 100;
const H = 40;

/** A line (e.g. matched devices) over bars (e.g. unexplained), one place per month. A month
 * without a value leaves a gap in the line. The numbers are in a table for screen readers. */
export function TrendChart({ label, lineLabel, barsLabel, points }: {
  label: string; lineLabel: string; barsLabel: string; points: TrendPoint[];
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language as Language;
  const top = Math.max(1, ...points.flatMap((p) => [p.line ?? 0, p.bars ?? 0]));
  const step = W / Math.max(1, points.length);
  const cx = (i: number) => step * i + step / 2;
  const cy = (v: number) => H - (v / top) * H;

  const pieces: { i: number; v: number }[][] = [];
  points.forEach((p, i) => {
    if (p.line === null) return void pieces.push([]);
    if (pieces.length === 0) pieces.push([]);
    pieces[pieces.length - 1]!.push({ i, v: p.line });
  });

  return (
    <figure className="trend-chart">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" width="100%" height="160" aria-hidden="true" focusable="false">
        {points.map((p, i) => p.bars === null ? null : (
          <rect key={p.period} x={cx(i) - step * 0.3} y={cy(p.bars)} width={step * 0.6} height={H - cy(p.bars)} fill="var(--bad)" opacity="0.6" />
        ))}
        {pieces.filter((piece) => piece.length > 0).map((piece) => (
          <polyline key={piece[0]!.i} points={piece.map(({ i, v }) => `${cx(i)},${cy(v)}`).join(" ")}
            fill="none" stroke="var(--accent)" strokeWidth="0.8" vectorEffect="non-scaling-stroke" />
        ))}
        {points.map((p, i) => p.line === null ? null : (
          <circle key={p.period} cx={cx(i)} cy={cy(p.line)} r="0.9" fill="var(--accent)" />
        ))}
      </svg>
      <p className="chart-key">
        <span className="swatch" style={{ background: "var(--accent)" }} aria-hidden="true" /> {lineLabel}
        <span className="swatch" style={{ background: "var(--bad)" }} aria-hidden="true" /> {barsLabel}
      </p>
      <table className="sr-only" aria-label={label}>
        <thead>
          <tr><th scope="col">{t("dashboards.chart.month")}</th><th scope="col">{lineLabel}</th><th scope="col">{barsLabel}</th></tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.period}>
              <th scope="row">{formatPeriod(p.period, lang)}</th>
              <td>{p.line === null ? "–" : formatNumber(p.line)}</td>
              <td>{p.bars === null ? "–" : formatNumber(p.bars)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
