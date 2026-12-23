import { useTranslation } from "react-i18next";
import { formatNumber } from "../../i18n/format";
import { TONE_COLOUR, type Tone } from "./tone";

export type Segment = { key: string; label: string; value: number; tone: Tone; href?: string;
  /** Its own colour, where several segments share a tone. */ colour?: string };

/** A horizontal bar split by share of the total. The table under it is the legend, the text
 * labels and the screen-reader version in one: each segment's name, count and share. A segment
 * with an `href` is a link in the table and in the bar. */
export function StackedBar({ label, segments }: { label: string; segments: Segment[] }) {
  const { t } = useTranslation();
  const total = segments.reduce((sum, s) => sum + s.value, 0);
  if (total === 0) return <p className="muted">{t("dashboards.chart.noDevices")}</p>;
  const share = (v: number) => (v / total) * 100;
  const fill = (s: Segment) => s.colour ?? TONE_COLOUR[s.tone];
  let start = 0;
  return (
    <figure className="stacked-bar">
      <svg width="100%" height="24" aria-hidden="true" focusable="false">
        {segments.filter((s) => s.value > 0).map((s) => {
          const x = start;
          start += share(s.value);
          const rect = <rect key={s.key} x={`${x}%`} y="0" width={`${share(s.value)}%`} height="24" fill={fill(s)} />;
          // Out of the tab order: the same link is in the table below.
          return s.href ? <a key={s.key} href={s.href} tabIndex={-1}>{rect}</a> : rect;
        })}
      </svg>
      <table className="chart-legend" aria-label={label}>
        <thead>
          <tr>
            <th scope="col">{t("dashboards.chart.group")}</th>
            <th scope="col" className="num">{t("dashboards.chart.devices")}</th>
            <th scope="col" className="num">{t("dashboards.chart.share")}</th>
          </tr>
        </thead>
        <tbody>
          {segments.map((s) => (
            <tr key={s.key}>
              <th scope="row">
                <span className="swatch" style={{ background: fill(s) }} aria-hidden="true" />
                {s.href ? <a href={s.href}>{s.label}</a> : s.label}
              </th>
              <td className="num">{formatNumber(s.value)}</td>
              <td className="num">{formatNumber(Math.round(share(s.value)))}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
