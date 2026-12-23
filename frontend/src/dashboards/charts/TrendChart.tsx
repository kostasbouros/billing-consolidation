import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod } from "../../i18n/format";

export type TrendPoint = { period: string; line: number | null; bars: number | null; bars2?: number | null };

const W = 100;
const H = 40;

/** A line (e.g. matched devices) over bars (e.g. unexplained), one place per month, and
 * optionally a second bar series beside the first. A month without a value leaves a gap in the
 * line. With `lineMax` (100 for a percentage) the line has its own scale, apart from the bars.
 * The numbers are in a table for screen readers. */
export function TrendChart({ label, lineLabel, barsLabel, bars2Label, lineMax, points }: {
  label: string; lineLabel: string; barsLabel: string; bars2Label?: string; lineMax?: number; points: TrendPoint[];
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language as Language;
  const barTop = Math.max(1, ...points.flatMap((p) => [p.bars ?? 0, p.bars2 ?? 0]));
  const top = lineMax ?? Math.max(barTop, ...points.map((p) => p.line ?? 0));
  const step = W / Math.max(1, points.length);
  const cx = (i: number) => step * i + step / 2;
  const cy = (v: number) => H - (v / top) * H;
  const by = (v: number) => H - (v / (lineMax ? barTop : top)) * H;
  const two = bars2Label !== undefined;
  const barW = step * (two ? 0.3 : 0.6);
  const lineDigits = lineMax ? 1 : 0;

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
          <rect key={p.period} x={cx(i) - step * 0.3} y={by(p.bars)} width={barW} height={H - by(p.bars)} fill="var(--bad)" opacity="0.6" />
        ))}
        {two && points.map((p, i) => p.bars2 === null || p.bars2 === undefined ? null : (
          <rect key={`${p.period}-2`} x={cx(i)} y={by(p.bars2)} width={barW} height={H - by(p.bars2)} fill="var(--warn)" opacity="0.6" />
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
        {two && <><span className="swatch" style={{ background: "var(--warn)" }} aria-hidden="true" /> {bars2Label}</>}
      </p>
      <table className="sr-only" aria-label={label}>
        <thead>
          <tr><th scope="col">{t("dashboards.chart.month")}</th><th scope="col">{lineLabel}</th><th scope="col">{barsLabel}</th>{two && <th scope="col">{bars2Label}</th>}</tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.period}>
              <th scope="row">{formatPeriod(p.period, lang)}</th>
              <td>{p.line === null ? "–" : formatNumber(p.line, lineDigits)}</td>
              <td>{p.bars === null ? "–" : formatNumber(p.bars)}</td>
              {two && <td>{p.bars2 === null || p.bars2 === undefined ? "–" : formatNumber(p.bars2)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
