import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";
import { useRoute } from "../route";
import { Removal } from "./Removal";

type Me = components["schemas"]["Me"];
export type Month = components["schemas"]["PeriodOut"];

/** "2026-12" → "2027-01". */
function nextMonth(period: string): string {
  const [y = 0, m = 1] = period.split("-").map(Number);
  return m === 12 ? `${y + 1}-01` : `${y}-${String(m + 1).padStart(2, "0")}`;
}

/** This month in Athens, as "YYYY-MM". */
function athensMonth(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Athens", year: "numeric", month: "2-digit" })
    .format(new Date()).slice(0, 7);
}

/** The month files are added to. Unlike the period picker it lists every opened month, run or
 * not; the default is the newest month that is not locked. */
export function MonthBar({ me, onMonth, onDeleted, refresh = 0 }: {
  me: Me;
  onMonth: (month: Month | null) => void;
  /** The month (YYYY-MM) that was just deleted. */
  onDeleted?: (period: string) => void;
  /** Changed by the screen when the month may have changed on the server (locked meanwhile). */
  refresh?: number;
}) {
  const { t, i18n } = useTranslation();
  const [route, go] = useRoute();
  const [months, setMonths] = useState<Month[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const deleteButton = useRef<HTMLButtonElement>(null);

  const load = useCallback(async () => {
    try {
      const { data } = await api.GET("/api/v1/periods");
      if (data) setMonths([...data].sort((a, b) => b.period.localeCompare(a.period)));
      else setFailed(true);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refresh]);

  const chosen = months?.find((m) => m.period === route.period);
  const fallback = months && (months.find((m) => m.status !== "locked") ?? months[0]);
  useEffect(() => {
    if (!months) return;
    if (!chosen && fallback) go({ period: fallback.period }, { replace: true });
    onMonth(chosen ?? null);
  }, [months, chosen, fallback, go, onMonth]);

  async function open(event: FormEvent) {
    event.preventDefault();
    const period = draft ?? suggestion;
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/periods", { body: { period } });
      if (data) {
        setDraft(null);
        await load();
        go({ period: data.period });
      } else setError(problemTitle(problem, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  if (failed) return <p role="alert" className="error">{t("imports.month.failed")}</p>;
  if (!months) return <p className="muted">{t("common.loading")}</p>;

  const lang = i18n.language as Language;
  const suggestion = months[0] ? nextMonth(months[0].period) : athensMonth();
  return (
    <>
    <div className="row monthbar">
      {months.length === 0 ? (
        <p className="muted">{t("imports.month.none")}</p>
      ) : (
        <label>
          {t("imports.month.label")}
          <select value={(chosen ?? fallback)?.period} onChange={(e) => go({ period: e.target.value })}>
            {months.map((m) => (
              <option key={m.period} value={m.period}>
                {t("imports.month.withStatus", {
                  period: formatPeriod(m.period, lang), status: t(`imports.month.status.${m.status}`),
                })}
              </option>
            ))}
          </select>
        </label>
      )}
      {chosen && me.permissions.includes("periods:delete") && (
        <button type="button" className="secondary" ref={deleteButton} aria-expanded={deleting === chosen.period}
          onClick={() => setDeleting(deleting === chosen.period ? null : chosen.period)}>
          {t("imports.month.delete")}
        </button>
      )}
      {me.permissions.includes("periods:create") && (
        <form onSubmit={open} className="row">
          <label>
            {t("imports.month.open")}
            <input type="month" required value={draft ?? suggestion} onChange={(e) => setDraft(e.target.value)} />
          </label>
          <button type="submit" className="secondary" disabled={busy}>{t("imports.month.openButton")}</button>
        </form>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </div>
    {chosen && deleting === chosen.period && (
      <Removal key={chosen.period} target={{ month: chosen.period }}
        onRemoved={() => { setDeleting(null); onDeleted?.(chosen.period); void load(); }}
        onCancel={() => { setDeleting(null); deleteButton.current?.focus(); }} />
    )}
    </>
  );
}
