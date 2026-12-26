import type { TFunction } from "i18next";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { SortHeads, useSort } from "../analysis/sorting";
import { TableBox } from "../analysis/TableBox";
import type { Column } from "../analysis/table";
import { api } from "../api/client";
import { formatDateTime, formatNumber } from "../i18n/format";
import { problemTitle } from "../admin/problem";
import { distributorName, type Distributor } from "./distributors";
import { issueText } from "./issueText";
import { Removal } from "./Removal";
import type { Batch, Issue } from "./useBatch";

const NONE: Batch[] = [];
const NO_LIST: Distributor[] = [];

/** The month's files, newest first until a header is chosen, with their issues on demand. */
export function History({ batches, canDownload, onReview, onMatch, onRemoved, distributors = NO_LIST, onDistributor }: {
  batches: Batch[] | "failed" | null;
  canDownload: boolean;
  onReview: (batchId: number) => void;
  /** Given to those who may match a file's columns. */
  onMatch?: (batchId: number) => void;
  /** Given to those who may remove a file: called once it is gone. */
  onRemoved?: (batch: Batch) => void;
  /** With an empty list, files show no distributor. */
  distributors?: Distributor[];
  /** Given to those who may choose a file's distributor: called after each change, also a refused one. */
  onDistributor?: () => void;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState<number | null>(null);
  const columns = useMemo((): Column<Batch>[] => [
    { key: "file", label: t("imports.drop.file"), value: (b) => b.original_filename },
    { key: "source", label: t("imports.history.source"), value: (b) => (b.source_type ? t(`imports.batch.source.${b.source_type}`) : null) },
    ...(distributors.length > 0 ? [{ key: "distributor", label: t("imports.distributor.title"), value: (b: Batch) => distributorOf(b, distributors, t) }] : []),
    { key: "stage", label: t("imports.history.stage"), value: (b) => t(`imports.batch.stage.${b.status}`) },
    { key: "rows", label: t("imports.history.rows"), value: (b) => b.row_count },
    { key: "rejected", label: t("imports.history.rejected"), value: (b) => b.rejected_count },
    { key: "uploaded", label: t("imports.history.uploaded"), value: (b) => b.uploaded_at },
  ], [t, distributors]);
  const { shown, sort, sortBy } = useSort(Array.isArray(batches) ? batches : NONE, columns);

  if (batches === "failed") return <p role="alert" className="error">{t("imports.history.failed")}</p>;
  if (batches === null) return <p className="muted">{t("common.loading")}</p>;
  if (batches.length === 0) return <p className="muted">{t("imports.history.empty")}</p>;

  const count = (n: number | null) => (n === null ? "–" : formatNumber(n));
  return (
    <>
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
            onMatch={onMatch && (() => onMatch(b.id))} onRemoved={onRemoved && (() => onRemoved(b))}
            span={columns.length + 1} distributors={distributors} onDistributor={onDistributor} />
        ))}
      </tbody>
    </table></TableBox>
    {distributors.length > 0 && onDistributor && <p className="muted">{t("imports.distributor.fromNextRun")}</p>}
    </>
  );
}

/** In words; an AX file has none, as it holds every distributor's devices. */
function distributorOf(b: Batch, distributors: Distributor[], t: TFunction): string {
  if (b.source_type === "ax") return "–";
  const found = distributors.find((d) => d.id === b.distributor_id);
  return found ? distributorName(found, t) : t("imports.distributor.none");
}

function DistributorChoice({ b, distributors, onChanged }: { b: Batch; distributors: Distributor[]; onChanged: () => void }) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState(b.distributor_id);
  const [error, setError] = useState<string | null>(null);
  const last = useRef(Promise.resolve());
  useEffect(() => setChosen(b.distributor_id), [b.distributor_id]);

  async function save(id: number | null) {
    setError(null);
    try {
      const { data, error: problem } = await api.PUT("/api/v1/imports/{batch_id}/distributor", {
        params: { path: { batch_id: b.id } }, body: { distributor_id: id },
      });
      if (!data) {
        setChosen(b.distributor_id);
        setError(problemTitle(problem, t("admin.distributors.notSaved")));
      }
      onChanged();
    } catch {
      setChosen(b.distributor_id);
      setError(t("common.unreachable"));
    }
  }

  return (
    <>
      <select aria-label={t("imports.distributor.of", { name: b.original_filename })} value={chosen ?? ""}
        onChange={(e) => {
          const id = Number(e.target.value) || null;
          setChosen(id);
          last.current = last.current.then(() => save(id)); // one at a time, so the last choice stands
        }}>
        <option value="">{t("imports.distributor.none")}</option>
        {distributors.filter((d) => !d.removed || d.id === b.distributor_id).map((d) => (
          <option key={d.id} value={d.id} disabled={d.removed}>{distributorName(d, t)}</option>
        ))}
      </select>
      {error && <p role="alert" className="error">{error}</p>}
    </>
  );
}

function BatchRow({ b, count, open, canDownload, onToggle, onReview, onMatch, onRemoved, span, distributors, onDistributor }: {
  b: Batch; count: (n: number | null) => string; open: boolean; canDownload: boolean;
  onToggle: () => void; onReview: () => void; onMatch?: () => void; onRemoved?: () => void;
  span: number; distributors: Distributor[]; onDistributor?: () => void;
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
        {distributors.length > 0 && (
          <td>
            {onDistributor && b.source_type !== "ax"
              ? <DistributorChoice b={b} distributors={distributors} onChanged={onDistributor} />
              : distributorOf(b, distributors, t)}
          </td>
        )}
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
          <td colSpan={span}>
            <Removal target={{ file: { id: b.id, name } }} onRemoved={onRemoved}
              onCancel={() => { setRemoving(false); button.current?.focus(); }} />
          </td>
        </tr>
      )}
      {open && (
        <tr>
          <td colSpan={span}><Issues batch={b} /></td>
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
