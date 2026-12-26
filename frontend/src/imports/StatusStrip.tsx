import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";
import type { Month } from "./MonthBar";
import type { Batch } from "./useBatch";

type Me = components["schemas"]["Me"];
type Run = components["schemas"]["RunOut"];

const SOURCES = ["invoice_3dt", "ax", "unit_listing"] as const;
const MOVING = ["queued", "running"];

/** Which sources the month has, its latest run, and the two steps that follow: start a run,
 * publish a finished one. A locked month refuses both, and says so. */
export function StatusStrip({ me, month, batches, distributors = false, onChanged, everyMs = 2000 }: {
  me: Me;
  month: Month;
  batches: Batch[];
  /** There are distributors to choose from. */
  distributors?: boolean;
  onChanged: () => void;
  everyMs?: number;
}) {
  const { t, i18n } = useTranslation();
  const [run, setRun] = useState<Run | null | undefined>(undefined);
  const [replaced, setReplaced] = useState<number | null>(null); // the run published before this one
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const may = (p: string) => me.permissions.includes(p);
  const locked = month.status === "locked";

  useEffect(() => {
    let live = true;
    api.GET("/api/v1/runs", { params: { query: { period: month.period, limit: 20 } } }).then(
      ({ data }) => {
        if (!live) return;
        if (!data) return setFailed(true);
        setRun(data.items[0] ?? null);
        setReplaced(data.items.find((r) => r.status === "published")?.id ?? null);
      },
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [month.period]);

  // Follow a queued or running run until it is done; one request at a time.
  const moving = run && MOVING.includes(run.status) ? run.id : null;
  useEffect(() => {
    if (moving === null) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const ask = async () => {
      try {
        const { data } = await api.GET("/api/v1/runs/{run_id}", { params: { path: { run_id: moving } } });
        if (!live) return;
        if (data) {
          setRun(data);
          if (!MOVING.includes(data.status)) return;
        }
      } catch {
        // asked again below
      }
      if (live) timer = setTimeout(() => void ask(), everyMs);
    };
    timer = setTimeout(() => void ask(), everyMs);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [moving, everyMs]);

  const refused = useCallback((problem: unknown) => {
    const missing = (problem as { missing?: unknown } | undefined)?.missing;
    setError(Array.isArray(missing)
      ? t("imports.strip.missingSources", { sources: missing.map((s) => t(`imports.batch.source.${String(s)}`)).join(", ") })
      : problemTitle(problem, t("common.unreachable")));
    onChanged(); // the month may have been locked meanwhile
  }, [t, onChanged]);

  async function start() {
    setAsking(false);
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/runs", {
        body: { period: month.period }, params: { header: { "Idempotency-Key": crypto.randomUUID() } },
      });
      if (data) setRun({ ...(run ?? {}), id: data.run_id, period: month.period, status: "queued" } as Run);
      else refused(problem);
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  async function publish(id: number) {
    setAsking(false);
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/runs/{run_id}/publish", { params: { path: { run_id: id } } });
      if (data) {
        setRun(data);
        setReplaced(data.id);
        onChanged();
      } else refused(problem);
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  const ready = new Set(batches.filter((b) => b.status === "ready").map((b) => b.source_type));
  const waiting = batches.filter((b) => b.status === "needs_review").length;
  const unassigned = distributors ? batches.filter((b) =>
    b.source_type === "invoice_3dt" && ["ready", "needs_review"].includes(b.status) && b.distributor_id === null).length : 0;
  const question = run ? t("imports.strip.publishAsk", { id: run.id, period: formatPeriod(month.period, i18n.language as Language) }) : "";
  return (
    <section className="strip panel">
      <ul className="sources" aria-label={t("imports.strip.sources")}>
        {SOURCES.map((s) => (
          <li key={s} className={ready.has(s) ? "ok" : "bad"}>
            {t("imports.strip.source", {
              source: t(`imports.batch.source.${s}`), state: t(ready.has(s) ? "imports.strip.ready" : "imports.strip.missing"),
            })}
          </li>
        ))}
      </ul>
      {waiting > 0 && !locked && <p className="waiting">{t("imports.strip.waiting", { count: waiting })}</p>}
      {unassigned > 0 && !locked && <p className="waiting">{t("imports.distributor.missing", { count: unassigned })}</p>}
      {failed ? <p role="alert" className="error">{t("imports.strip.runsFailed")}</p>
        : run === undefined ? <p className="muted">{t("common.loading")}</p>
        : <p aria-live="polite">{run ? t(`imports.strip.${run.status}`, { id: run.id }) : t("imports.strip.noRun")}</p>}
      {locked ? (
        <p className="muted">{t("imports.strip.locked")}</p>
      ) : run !== undefined && (
        <div className="row">
          {may("runs:create") && !(run && MOVING.includes(run.status)) && (
            <button type="button" className="secondary" disabled={busy} onClick={() => void start()}>{t("imports.strip.start")}</button>
          )}
          {may("runs:publish") && run?.status === "succeeded" && (
            <button type="button" disabled={busy || asking} onClick={() => setAsking(true)}>{t("imports.strip.publish")}</button>
          )}
        </div>
      )}
      {asking && !locked && run?.status === "succeeded" && (
        <div role="group" aria-label={question} className="row confirm ask">
          <p><strong>{question}</strong> {replaced !== null && t("imports.strip.publishReplaces", { id: replaced })} {t("imports.strip.publishWhat")}</p>
          <button type="button" disabled={busy} onClick={() => void publish(run.id)}>{t("imports.strip.publish")}</button>
          <button type="button" className="secondary" onClick={() => setAsking(false)}>{t("common.cancel")}</button>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
