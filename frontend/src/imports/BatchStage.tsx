import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { SETTLED, useBatch, type Batch, type BatchError, type Issue } from "./useBatch";

/** An import's stage in words, with its detected source; a failed one lists its issues. */
export function BatchStage({ batch, issues, error }: { batch?: Batch; issues?: Issue[]; error?: BatchError }) {
  const { t } = useTranslation();
  if (error === "gone") return <span className="error">{t("imports.batch.gone")}</span>;
  if (error === "signedOut") return <span className="error">{t("imports.batch.signedOut")}</span>;
  if (!batch) return error ? <span className="error">{t("common.unreachable")}</span> : <span className="muted">{t("common.loading")}</span>;
  const failed = batch.status === "failed";
  return (
    <span className="stage" aria-live="polite">
      <span className={failed ? "error" : undefined}>{t(`imports.batch.stage.${batch.status}`)}</span>
      {batch.source_type && <><span aria-hidden="true"> · </span><span className="muted">{t(`imports.batch.source.${batch.source_type}`)}</span></>}
      {error && <><span aria-hidden="true"> · </span><span className="error">{t("common.unreachable")}</span></>}
      {failed && issues && issues.length > 0 && (
        <ul className="issues">{issues.map((i) => <li key={i.id}>{i.message}</li>)}</ul>
      )}
    </span>
  );
}

/** A sent file, followed until it settles; `onSettled` lets the screen reload the month. After
 * that `listed`, the same import in the month's list, says when a person confirmed or replaced it. */
export function FollowBatch({ id, listed, onSettled }: { id: number; listed?: Batch; onSettled?: () => void }) {
  const { batch, issues, error } = useBatch(id);
  const settled = batch !== undefined && SETTLED.includes(batch.status);
  useEffect(() => {
    if (settled) onSettled?.();
  }, [settled, onSettled]);
  return <BatchStage batch={settled && listed && SETTLED.includes(listed.status) ? listed : batch} issues={issues} error={error} />;
}
