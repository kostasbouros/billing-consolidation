import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { issueText } from "./issueText";
import { SETTLED, useBatch, type Batch, type BatchError, type Issue } from "./useBatch";

/** An import's stage in words, with its detected source; one that was not loaded lists its issues.
 * `onMatch` is given to those who may match its columns. */
export function BatchStage({ batch, issues, error, onMatch }: {
  batch?: Batch; issues?: Issue[]; error?: BatchError; onMatch?: (batchId: number) => void;
}) {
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
      {batch.status === "needs_mapping" && onMatch && (
        <> <button type="button" className="link" aria-label={t("imports.history.matchOf", { name: batch.original_filename })}
          onClick={() => onMatch(batch.id)}>{t("imports.history.match")}</button></>
      )}
      {(failed || batch.status === "needs_mapping") && issues && issues.length > 0 && (
        <ul className="issues">{issues.map((i) => <li key={i.id}>{issueText(i, t)}</li>)}</ul>
      )}
    </span>
  );
}

/** A sent file, followed until it settles; `onSettled` lets the screen reload the month. After
 * that `listed`, the same import in the month's list, says when a person confirmed or replaced it. */
export function FollowBatch({ id, listed, onSettled, onMatch }: {
  id: number; listed?: Batch; onSettled?: (batch: Batch) => void; onMatch?: (batchId: number) => void;
}) {
  const { batch, issues, error } = useBatch(id);
  const settled = batch !== undefined && SETTLED.includes(batch.status);
  useEffect(() => {
    if (settled) onSettled?.(batch);
  }, [settled, onSettled]); // told once, when it settles
  return <BatchStage batch={settled && listed && SETTLED.includes(listed.status) ? listed : batch} issues={issues} error={error}
    onMatch={listed?.status === "needs_mapping" ? onMatch : undefined} />;
}
