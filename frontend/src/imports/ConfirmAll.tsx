import { useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { Batch } from "./useBatch";

/** Confirms the month's files that wait, one after the other: 3DTracking alone sends an invoice per
 * reseller. One that is refused is named with the reason, and the others still go. */
export function ConfirmAll({ waiting, onDone }: { waiting: Batch[]; onDone: () => void }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [confirmed, setConfirmed] = useState<number | null>(null);
  const [refused, setRefused] = useState<string[]>([]);

  async function go() {
    setBusy(true);
    setConfirmed(null);
    setRefused([]);
    let done = 0;
    const problems: string[] = [];
    for (const { id, original_filename: name } of waiting) {
      let reason = t("common.unreachable");
      try {
        const { data, error } = await api.POST("/api/v1/imports/{batch_id}/confirm", { params: { path: { batch_id: id } } });
        if (data) {
          done += 1;
          continue;
        }
        reason = problemTitle(error, reason);
      } catch {
        // named below as unreachable
      }
      problems.push(t("imports.confirmAll.refused", { name, reason }));
    }
    setConfirmed(done);
    setRefused(problems);
    setBusy(false);
    onDone();
  }

  return (
    <>
      {waiting.length > 1 && (
        <div className="row">
          <button type="button" className="secondary" disabled={busy} onClick={() => void go()}>
            {t("imports.confirmAll.button", { count: waiting.length })}
          </button>
          <span className="muted">{t("imports.confirmAll.help")}</span>
        </div>
      )}
      <p role="status" className="removed">{confirmed !== null && t("imports.confirmAll.done", { count: confirmed })}</p>
      {refused.length > 0 && <div role="alert" className="error">{refused.map((r) => <p key={r}>{r}</p>)}</div>}
    </>
  );
}
