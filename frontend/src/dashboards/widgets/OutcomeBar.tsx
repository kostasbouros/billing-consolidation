import { useTranslation } from "react-i18next";
import { StackedBar } from "../charts/StackedBar";
import type { Tone } from "../charts/tone";
import { FilterLine, useDrill, type ViewProps } from "./common";

/** The engine's outcomes in the order a reader goes through them: matched, explained, open. */
export const OUTCOMES = [
  "matched_id", "matched_vehicle", "routes", "template", "standby", "once",
  "own_category", "ended_line_still_invoiced", "unexplained", "ax_only",
] as const;

/** On the 3DT invoice but in no figure: the unit is Inactive and AX does not bill it (ADR 0015). */
export const LEFT_OUT = "inactive_not_billed";

export const OUTCOME_TONE: Record<string, Tone> = {
  matched_id: "ok", matched_vehicle: "ok", routes: "info", template: "info", standby: "info", once: "info", own_category: "info",
  ended_line_still_invoiced: "warn", unexplained: "bad", ax_only: "warn",
  [LEFT_OUT]: "muted",
};

export function OutcomeBar({ widget, data, period, run }: ViewProps) {
  const { t } = useTranslation();
  const drill = useDrill(widget, period, run);
  const counts = (data.segments ?? {}) as Record<string, number>;
  const segments = OUTCOMES.filter((o) => counts[o] !== undefined).map((o) => ({
    key: o, label: t(`dashboards.outcome.${o}`), value: counts[o]!, tone: OUTCOME_TONE[o] ?? "muted",
    colour: `var(--outcome-${o.replaceAll("_", "-")})`,
    href: drill({ outcome: o }) ?? undefined,
  }));
  return (
    <>
      <h3>{t("dashboards.widget.outcome_bar")}</h3>
      <FilterLine widget={widget} />
      <StackedBar label={t("dashboards.widget.outcome_bar")} segments={segments} />
    </>
  );
}
