import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatPeriod } from "../i18n/format";

type Impact = components["schemas"]["RemovalOut"];
export type Target = { file: { id: number; name: string } } | { month: string };

const impactOf = (target: Target) => "file" in target
  ? api.GET("/api/v1/imports/{batch_id}/removal", { params: { path: { batch_id: target.file.id } } })
  : api.GET("/api/v1/periods/{period}/removal", { params: { path: { period: target.month } } });
const remove = (target: Target) => "file" in target
  ? api.DELETE("/api/v1/imports/{batch_id}", { params: { path: { batch_id: target.file.id } } })
  : api.DELETE("/api/v1/periods/{period}", { params: { path: { period: target.month } } });

/** Asks before removing a file or deleting a month: what goes, what stays, and that it can't be
 * undone. A month must also be typed. The caller gives a `key` per target. */
export function Removal({ target, onRemoved, onCancel }: {
  target: Target;
  onRemoved: () => void;
  onCancel: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [impact, setImpact] = useState<Impact | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const question = useRef<HTMLParagraphElement>(null);
  const month = "month" in target ? target.month : null;
  const id = "file" in target ? target.file.id : target.month;

  useEffect(() => {
    question.current?.focus();
    let live = true;
    impactOf(target).then(
      ({ data, error: problem }) => {
        if (!live) return;
        if (data) setImpact(data);
        else setError(problemTitle(problem, t("common.unreachable")));
      },
      () => live && setError(t("common.unreachable")),
    );
    return () => {
      live = false;
    };
  }, [id]); // the target is new on every render; its id is not

  async function go() {
    setBusy(true);
    setError(null);
    try {
      const { data, error: problem } = await remove(target);
      if (data) return onRemoved();
      setError(problemTitle(problem, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    }
    setBusy(false);
  }

  const named = (period: string) => formatPeriod(period, i18n.language as Language);
  const ask = "file" in target
    ? t("imports.removal.askFile", { name: target.file.name })
    : t("imports.removal.askMonth", { period: named(target.month) });
  return (
    <div role="group" aria-label={ask} className="confirm removal">
      <p ref={question} tabIndex={-1}><strong>{ask}</strong></p>
      {impact ? <Consequences impact={impact} month={month} named={named} /> : !error && <p className="muted">{t("common.loading")}</p>}
      {impact && month && (
        <label>
          {t("imports.removal.type", { period: month })}
          <input value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />
        </label>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <div className="row">
        {impact && (
          <button type="button" className="danger" disabled={busy || (month !== null && typed.trim() !== month)} onClick={() => void go()}>
            {t(month ? "imports.removal.delete" : "imports.removal.remove")}
          </button>
        )}
        <button type="button" className="secondary" disabled={busy} onClick={onCancel}>{t("common.cancel")}</button>
      </div>
    </div>
  );
}

function Consequences({ impact, month, named }: { impact: Impact; month: string | null; named: (period: string) => string }) {
  const { t } = useTranslation();
  const n = (key: string, count: number) => t(`imports.removal.${key}`, { count });
  return (
    <ul>
      {month ? (
        <li>{t("imports.removal.monthGoes", { files: n("files", impact.files), runs: n("runs", impact.runs), exports: n("exports", impact.exports) })}</li>
      ) : (
        <>
          <li>{impact.runs ? n("fileRuns", impact.runs) : t("imports.removal.unused")}</li>
          {impact.exports > 0 && <li>{n("fileExports", impact.exports)}</li>}
        </>
      )}
      {month && impact.trends.includes(month) && <li>{t("imports.removal.trends")}</li>}
      {impact.unpublished.filter((p) => p !== month).map((p) => <li key={p}>{t("imports.removal.unpublished", { period: named(p) })}</li>)}
      {impact.cases > 0 && <li>{n("cases", impact.cases)}</li>}
      <li>{t("imports.removal.noUndo")}</li>
    </ul>
  );
}
