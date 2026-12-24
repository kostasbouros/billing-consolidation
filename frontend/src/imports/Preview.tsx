import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Language } from "../i18n";
import { formatDateTime, formatNumber, formatPeriod } from "../i18n/format";
import type { Batch } from "./useBatch";

type PreviewOut = components["schemas"]["PreviewOut"];

/** What a loaded file holds, before anyone relies on it, and the confirm step. With `ready` (a
 * confirmed import of the same source and month) confirming replaces that one first. */
export function Preview({ batch, ready, canConfirm, onMatch, onChanged, onRefused }: {
  batch: Batch;
  ready?: Batch;
  canConfirm: boolean;
  /** Given to those who may match the file's columns again. */
  onMatch?: () => void;
  onChanged: () => void;
  /** The server refused: the month may be locked, or a replace went through before the
   * confirm failed. The review stays open; the screen reads the month again. */
  onRefused?: () => void;
}) {
  const { t, i18n } = useTranslation();
  const [preview, setPreview] = useState<PreviewOut | "not_read" | "failed" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api.GET("/api/v1/imports/{batch_id}/preview", { params: { path: { batch_id: batch.id } } }).then(
      ({ data, response }) => live && setPreview(data ?? (response.status === 409 ? "not_read" : "failed")),
      () => live && setPreview("failed"),
    );
    return () => {
      live = false;
    };
  }, [batch.id]);

  function refused(message: string) {
    setError(message);
    onRefused?.();
  }

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      if (ready) {
        const replaced = await api.POST("/api/v1/imports/{batch_id}/supersede", {
          params: { path: { batch_id: ready.id } }, body: { by: batch.id },
        });
        if (!replaced.data) return refused(problemTitle(replaced.error, t("common.unreachable")));
      }
      const confirmed = await api.POST("/api/v1/imports/{batch_id}/confirm", { params: { path: { batch_id: batch.id } } });
      if (!confirmed.data) return refused(problemTitle(confirmed.error, t("common.unreachable")));
      onChanged();
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  if (preview === null) return <p className="muted">{t("common.loading")}</p>;
  if (preview === "not_read") return <p className="muted">{t("imports.preview.notRead")}</p>;
  if (preview === "failed") return <p role="alert" className="error">{t("imports.preview.failed")}</p>;

  const p = preview;
  const prev = p.previous;
  const match = batch.column_match;
  const count = (label: string, n: number) => (
    <li><span className="muted">{t(`imports.preview.${label}`)}</span><strong>{formatNumber(n)}</strong></li>
  );
  return (
    <section className="preview panel" aria-label={batch.original_filename}>
      <ul className="counts" aria-label={t("imports.preview.counts", { name: batch.original_filename })}>
        {count("rowsRead", p.rows_read)}
        {count("rowsRejected", p.rows_rejected)}
        {count("uniqueDevices", p.unique_devices)}
        {count("blankKey", p.blank_key_rows)}
      </ul>
      <p className="muted">
        {prev
          ? t("imports.preview.against", {
            period: formatPeriod(prev.period, i18n.language as Language), added: formatNumber(prev.new_devices),
            removed: formatNumber(prev.removed_devices), companies: formatNumber(prev.new_companies),
          })
          : t("imports.preview.noEarlier")}
      </p>
      <div className="sides">
        <TableBox label={t("imports.preview.sheets")}><table className="grid" aria-label={t("imports.preview.sheets")}>
          <thead><tr><th>{t("imports.preview.sheet")}</th><th>{t("imports.preview.rows")}</th></tr></thead>
          <tbody>
            {Object.entries(p.rows_per_sheet).map(([sheet, n]) => (
              <tr key={sheet}><td>{sheet}</td><td>{formatNumber(n)}</td></tr>
            ))}
          </tbody>
        </table></TableBox>
        {p.issues_by_code.length > 0 && (
          <TableBox label={t("imports.preview.issues")}><table className="grid" aria-label={t("imports.preview.issues")}>
            <thead>
              <tr><th>{t("imports.history.severity")}</th><th>{t("imports.preview.code")}</th><th>{t("imports.preview.count")}</th></tr>
            </thead>
            <tbody>
              {p.issues_by_code.map((i) => (
                <tr key={`${i.severity}-${i.code}`}>
                  <td>{t(`imports.preview.severity.${i.severity}`)}</td><td><code>{i.code}</code></td><td>{formatNumber(i.count)}</td>
                </tr>
              ))}
            </tbody>
          </table></TableBox>
        )}
      </div>
      {match && match.how !== "similar" && match.at && (
        <p>{t(`imports.match.by.${match.how}`, { name: match.by ?? "—", at: formatDateTime(match.at) })}</p>
      )}
      {(canConfirm || onMatch) && (
        <div className="row">
          {canConfirm && (
          <button type="button" disabled={busy} onClick={() => void confirm()}>
            {ready ? t("imports.preview.confirmReplace", { id: ready.id }) : t("imports.preview.confirm")}
          </button>
          )}
          {onMatch && <button type="button" className="secondary" disabled={busy} onClick={onMatch}>{t("imports.match.change")}</button>}
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
