import { useTranslation } from "react-i18next";
import type { Language } from "../../i18n";
import { formatNumber, formatPeriod, shortPeriod } from "../../i18n/format";

export type TrendPoint = { period: string; line: number | null; bars: number | null; bars2?: number | null };

const W = 100;
const H = 100;
/** At most about this many month labels, so they don't run into each other. */
const LABELS = 6;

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
  const pc = (v: number) => `${v}%`;
  const every = Math.ceil(points.length / LABELS);
  const lineDigits = lineMax ? 1 : 0;

  const pieces: { i: number; v: number }[][] = [];
  points.forEach((p, i) => {
    if (p.line === null) return void pieces.push([]);
    if (pieces.length === 0) pieces.push([]);
    pieces[pieces.length - 1]!.push({ i, v: p.line });
  });

  return (
    <figure className="trend-chart">
      <div className="plot" aria-hidden="true">
        <div className="axis"><span>{formatNumber(two || lineMax ? barTop : top)}</span><span>0</span></div>
        {/* Bars and dots are placed in percent, so a dot stays round at any width; only the lines
            are in the stretched inner drawing. */}
        <svg width="100%" height="100%" focusable="false">
          {points.map((p, i) => p.bars === null ? null : (
            <rect key={p.period} x={pc(cx(i) - step * 0.3)} y={pc(by(p.bars))} width={pc(barW)} height={pc(H - by(p.bars))} fill="var(--bad)" opacity="0.6" />
          ))}
          {two && points.map((p, i) => p.bars2 === null || p.bars2 === undefined ? null : (
            <rect key={`${p.period}-2`} x={pc(cx(i))} y={pc(by(p.bars2))} width={pc(barW)} height={pc(H - by(p.bars2))} fill="var(--warn)" opacity="0.6" />
          ))}
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" width="100%" height="100%" overflow="visible">
            {pieces.filter((piece) => piece.length > 0).map((piece) => (
              <polyline key={piece[0]!.i} points={piece.map(({ i, v }) => `${cx(i)},${cy(v)}`).join(" ")}
                fill="none" stroke="var(--accent)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            ))}
          </svg>
          {points.map((p, i) => p.line === null ? null : (
            <circle key={p.period} cx={pc(cx(i))} cy={pc(cy(p.line))} r="4" fill="var(--accent)" stroke="var(--surface)" strokeWidth="1.5" />
          ))}
        </svg>
        {lineMax && <div className="axis right"><span>{formatNumber(lineMax)}</span><span>0</span></div>}
        <div className="months">
          {points.map((p, i) => (points.length - 1 - i) % every === 0
            && <span key={p.period} style={{ left: pc(cx(i)) }}>{shortPeriod(p.period)}</span>)}
        </div>
      </div>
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
