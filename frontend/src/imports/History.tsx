import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { SortHeads, useSort } from "../analysis/sorting";
import { TableBox } from "../analysis/TableBox";
import type { Column } from "../analysis/table";
import { api } from "../api/client";
import { formatDateTime, formatNumber } from "../i18n/format";
import { issueText } from "./issueText";
import { Removal } from "./Removal";
import type { Batch, Issue } from "./useBatch";

const NONE: Batch[] = [];

/** The month's files, newest first until a header is chosen, with their issues on demand. */
export function History({ batches, canDownload, onReview, onMatch, onRemoved }: {
  batches: Batch[] | "failed" | null;
  canDownload: boolean;
  onReview: (batchId: number) => void;
  /** Given to those who may match a file's columns. */
  onMatch?: (batchId: number) => void;
  /** Given to those who may remove a file: called once it is gone. */
  onRemoved?: (batch: Batch) => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<number | null>(null);
  const columns = useMemo((): Column<Batch>[] => [
    { key: "file", label: t("imports.drop.file"), value: (b) => b.original_filename },
    { key: "source", label: t("imports.history.source"), value: (b) => (b.source_type ? t(`imports.batch.source.${b.source_type}`) : null) },
    { key: "stage", label: t("imports.history.stage"), value: (b) => t(`imports.batch.stage.${b.status}`) },
    { key: "rows", label: t("imports.history.rows"), value: (b) => b.row_count },
    { key: "rejected", label: t("imports.history.rejected"), value: (b) => b.rejected_count },
    { key: "uploaded", label: t("imports.history.uploaded"), value: (b) => b.uploaded_at },
  ], [t]);
  const { shown, sort, sortBy } = useSort(Array.isArray(batches) ? batches : NONE, columns);

  if (batches === "failed") return <p role="alert" className="error">{t("imports.history.failed")}</p>;
  if (batches === null) return <p className="muted">{t("common.loading")}</p>;
  if (batches.length === 0) return <p className="muted">{t("imports.history.empty")}</p>;

  const count = (n: number | null) => (n === null ? "–" : formatNumber(n));
  return (
    <TableBox label={t("imports.history.title")}><table className="grid files" aria-label={t("imports.history.title")}>
      <thead>
        <tr>
          <SortHeads columns={columns} sort={sort} sortBy={sortBy} />
          <th><span className="sr-only">{t("common.actions")}</span></th>
        </tr>
      </thead>
      <tbody>
        {shown.map((b) => (
          <BatchRow key={b.id} b={b} count={count} open={open === b.id} canDownload={canDownload}
            onToggle={() => setOpen(open === b.id ? null : b.id)} onReview={() => onReview(b.id)}
            onMatch={onMatch && (() => onMatch(b.id))} onRemoved={onRemoved && (() => onRemoved(b))} />
        ))}
      </tbody>
    </table></TableBox>
  );
}

function BatchRow({ b, count, open, canDownload, onToggle, onReview, onMatch, onRemoved }: {
  b: Batch; count: (n: number | null) => string; open: boolean; canDownload: boolean;
  onToggle: () => void; onReview: () => void; onMatch?: () => void; onRemoved?: () => void;
}) {
  const { t } = useTranslation();
  const [removing, setRemoving] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const name = b.original_filename;
  return (
    <>
      <tr>
        <td>{name}</td>
        <td>{b.source_type ? t(`imports.batch.source.${b.source_type}`) : t("imports.history.unknownSource")}</td>
        <td className={b.status === "failed" ? "error" : undefined}>{t(`imports.batch.stage.${b.status}`)}</td>
        <td>{count(b.row_count)}</td>
        <td>{count(b.rejected_count)}</td>
        <td>{formatDateTime(b.uploaded_at)}</td>
        <td className="actions">
          {b.status === "needs_review" && (
            <button type="button" className="link" aria-label={t("imports.history.reviewOf", { name })} onClick={onReview}>
              {t("imports.history.review")}
            </button>
          )}
          {b.status === "needs_mapping" && onMatch && (
            <button type="button" className="link" aria-label={t("imports.history.matchOf", { name })} onClick={onMatch}>
              {t("imports.history.match")}
            </button>
          )}
          <button type="button" className="link" aria-expanded={open} aria-label={t("imports.history.issuesOf", { name })}
            onClick={onToggle}>
            {t("imports.history.issues")}
          </button>
          {canDownload && (
            <a href={`/api/v1/imports/${b.id}/download`} aria-label={t("imports.history.downloadOf", { name })}>
              {t("imports.history.download")}
            </a>
          )}
          {onRemoved && (
            <button type="button" className="link" ref={button} aria-expanded={removing}
              aria-label={t("imports.history.removeOf", { name })} onClick={() => setRemoving(!removing)}>
              {t("imports.removal.remove")}
            </button>
          )}
        </td>
      </tr>
      {removing && onRemoved && (
        <tr>
          <td colSpan={7}>
            <Removal target={{ file: { id: b.id, name } }} onRemoved={onRemoved}
              onCancel={() => { setRemoving(false); button.current?.focus(); }} />
          </td>
        </tr>
      )}
      {open && (
        <tr>
          <td colSpan={7}><Issues batch={b} /></td>
        </tr>
      )}
    </>
  );
}

function Issues({ batch }: { batch: Batch }) {
  const { t } = useTranslation();
  const [items, setItems] = useState<Issue[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async (cursor: string | null) => {
    try {
      const { data } = await api.GET("/api/v1/imports/{batch_id}/issues", {
        params: { path: { batch_id: batch.id }, query: { limit: 200, ...(cursor && { cursor }) } },
      });
      if (!data) return setFailed(true);
      setItems((old) => [...(cursor && old ? old : []), ...data.items]);
      setNext(data.next_cursor ?? null);
    } catch {
      setFailed(true);
    }
  }, [batch.id]);

  useEffect(() => {
    void load(null);
  }, [load]);
  if (failed) return <p role="alert" className="error">{t("imports.history.issuesFailed")}</p>;
  if (items === null) return <p className="muted">{t("common.loading")}</p>;
  if (items.length === 0) return <p className="muted">{t("imports.history.none")}</p>;

  const where = (i: Issue) =>
    [i.sheet, i.row === null ? null : t("imports.history.row", { row: i.row }), i.column].filter(Boolean).join(", ");
  return (
    <>
      <TableBox label={t("imports.history.issuesOf", { name: batch.original_filename })}><table className="grid" aria-label={t("imports.history.issuesOf", { name: batch.original_filename })}>
        <thead>
          <tr>
            <th>{t("imports.history.severity")}</th><th>{t("imports.preview.code")}</th>
            <th>{t("imports.history.message")}</th><th>{t("imports.history.where")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((i) => (
            <tr key={i.id}>
              <td>{t(`imports.preview.severity.${i.severity}`)}</td><td><code>{i.code}</code></td>
              <td>{issueText(i, t)}</td><td>{where(i)}</td>
            </tr>
          ))}
        </tbody>
      </table></TableBox>
      {next && <button type="button" className="secondary" onClick={() => void load(next)}>{t("imports.history.more")}</button>}
    </>
  );
}
