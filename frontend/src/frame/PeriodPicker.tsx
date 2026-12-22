import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";
import { useRoute } from "../route";
import { choices, defaultChoice, type PeriodChoice } from "./runs";

type Me = components["schemas"]["Me"];

/** The month whose results every screen shows. The choice lives in the address (period and
 * run), so a link opens the same month; a run the user cannot see is replaced by the default. */
export function PeriodPicker({ me }: { me: Me }) {
  const { t, i18n } = useTranslation();
  const [route, go] = useRoute();
  const [list, setList] = useState<PeriodChoice[] | null>(null);
  const [failed, setFailed] = useState(false);
  const canSeeUnpublished = me.permissions.includes("runs:create");

  useEffect(() => {
    api.GET("/api/v1/runs", { params: { query: { limit: 200 } } }).then(
      ({ data }) => (data ? setList(choices(data.items, canSeeUnpublished)) : setFailed(true)),
      () => setFailed(true),
    );
  }, [canSeeUnpublished]);

  const chosen = list?.find((c) => c.runId === route.run && c.period === route.period);
  // A stale run (replaced by a re-run) or a month alone opens that month; anything else the default.
  const fallback = list && (list.find((c) => c.period === route.period) ?? defaultChoice(list));
  const stale = route.period !== undefined || route.run !== undefined;
  useEffect(() => {
    if (failed || (list && !fallback)) {
      // Nothing this user may see: take out a month and run left by a link or a previous user.
      if (stale) go({ period: undefined, run: undefined }, { replace: true });
      return;
    }
    if (list && fallback && !chosen) go({ period: fallback.period, run: fallback.runId }, { replace: true });
  }, [list, failed, chosen, fallback, stale, go]);

  if (failed) return <p role="alert" className="error period">{t("frame.period.failed")}</p>;
  if (!list) return null;
  if (list.length === 0) return <p className="muted period">{t("frame.period.none")}</p>;

  const lang = i18n.language as Language;
  return (
    <label className="period">
      {t("frame.period.label")}
      <select value={(chosen ?? fallback)?.period} onChange={(e) => {
        const next = list.find((c) => c.period === e.target.value);
        if (next) go({ period: next.period, run: next.runId });
      }}>
        {list.map((c) => {
          const name = formatPeriod(c.period, lang);
          return (
            <option key={c.period} value={c.period}>
              {c.published ? name : t("frame.period.notPublished", { period: name })}
            </option>
          );
        })}
      </select>
    </label>
  );
}
