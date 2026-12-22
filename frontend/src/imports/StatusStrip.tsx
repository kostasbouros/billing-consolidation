import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Month } from "./MonthBar";
import type { Batch } from "./useBatch";

type Me = components["schemas"]["Me"];
type Run = components["schemas"]["RunOut"];

const SOURCES = ["invoice_3dt", "ax", "unit_listing"] as const;
const MOVING = ["queued", "running"];

/** Which sources the month has, its latest run, and the two steps that follow: start a run,
 * publish a finished one. A locked month refuses both, and says so. */
export function StatusStrip({ me, month, batches, onChanged, everyMs = 2000 }: {
  me: Me;
  month: Month;
  batches: Batch[];
  onChanged: () => void;
  everyMs?: number;
}) {
  const { t } = useTranslation();
  const [run, setRun] = useState<Run | null | undefined>(undefined);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const may = (p: string) => me.permissions.includes(p);
  const locked = month.status === "locked";

  useEffect(() => {
    let live = true;
    api.GET("/api/v1/runs", { params: { query: { period: month.period, limit: 20 } } }).then(
      ({ data }) => live && (data ? setRun(data.items[0] ?? null) : setFailed(true)),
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
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await api.POST("/api/v1/runs/{run_id}/publish", { params: { path: { run_id: id } } });
      if (data) {
        setRun(data);
        onChanged();
      } else refused(problem);
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  const ready = new Set(batches.filter((b) => b.status === "ready").map((b) => b.source_type));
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
            <button type="button" disabled={busy} onClick={() => void publish(run.id)}>{t("imports.strip.publish")}</button>
          )}
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
