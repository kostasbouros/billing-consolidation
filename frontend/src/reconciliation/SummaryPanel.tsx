import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { formatDateTime } from "../i18n/format";

type Me = components["schemas"]["Me"];
type SummaryOut = components["schemas"]["SummaryOut"];

/** The month's AI summary (ADR 0007). Hidden when the server has it off or it cannot load. */
export function SummaryPanel({ me, period, pollMs = 3000 }: { me: Me; period: string; pollMs?: number }) {
  const { t, i18n } = useTranslation();
  const [state, setState] = useState<SummaryOut | null>(null);
  const [error, setError] = useState("");
  const alive = useRef(true);

  const load = useCallback(async () => {
    const { data } = await api.GET("/api/v1/periods/{period}/summary", { params: { path: { period } } });
    if (alive.current) setState(data ?? null);
    return data;
  }, [period]);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; };
  }, [load]);

  // While one is being written, look again until it is done.
  useEffect(() => {
    if (!state?.writing) return;
    const timer = setTimeout(() => void load(), pollMs);
    return () => clearTimeout(timer);
  }, [state, load, pollMs]);

  if (!state?.enabled) return null;

  async function write() {
    setError("");
    const lang = i18n.language.startsWith("en") ? "en" : "el";
    const { data, error: problem } = await api.POST("/api/v1/periods/{period}/summary", {
      params: { path: { period } }, body: { lang },
    });
    if (!alive.current) return;
    if (!data) return setError(problemTitle(problem, t("summary.failed")));
    await load();
  }

  const summary = state.summary;
  return (
    <section className="summary" aria-labelledby="summary-title">
      <h2 id="summary-title">{t("summary.title")}</h2>
      {summary ? (
        <>
          {summary.stale && <p className="error">{t("summary.stale")}</p>}
          <p className="summary-text">{summary.text}</p>
          <p className="muted">{t("summary.written", { model: summary.model, at: formatDateTime(summary.written_at) })}</p>
          <details>
            <summary>{t("summary.sent")}</summary>
            <pre>{JSON.stringify(summary.facts, null, 2)}</pre>
          </details>
        </>
      ) : <p className="muted">{t("summary.none")}</p>}
      {me.permissions.includes("runs:create") && (
        <button type="button" disabled={state.writing} onClick={() => void write()}>
          {summary ? t("summary.again") : t("summary.write")}
        </button>
      )}
      <span role="status">
        {state.writing && t("summary.writing")}
        {!state.writing && state.error && <span className="error">{t("summary.lastFailed", { error: state.error })}</span>}
        {error && <span className="error">{error}</span>}
      </span>
    </section>
  );
}
