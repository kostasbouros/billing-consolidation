import { useState, type DragEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { TableBox } from "../analysis/TableBox";
import { formatNumber } from "../i18n/format";
import type { Distributor } from "./distributors";
import { uploadOne, type AxEntity } from "./upload";

type State = "listed" | "sending" | "sent" | "refused" | "unreachable" | "wrong_type";
type Row = { id: string; file: File; ax: AxEntity | null; distributor: number | null; state: State; message?: string; batchId?: number };

const ACCEPTED = /\.(xlsx|csv)$/i;
const SENDABLE: State[] = ["listed", "unreachable"];

/** Files for one month: listed first (a CSV gets its AX business line, a 3DTracking file its distributor), then sent one by one.
 * `sent` renders a sent file's import (its progress), given the batch id. */
export function Dropzone({ period, locked, upload = uploadOne, onUploaded, onRefused, sent, distributors = [] }: {
  period: string;
  locked: boolean;
  upload?: typeof uploadOne;
  onUploaded: (batchId: number) => void;
  /** The server refused a file: the month may have changed (been locked) meanwhile. */
  onRefused?: () => void;
  sent?: (batchId: number) => ReactNode;
  distributors?: Distributor[];
}) {
  const { t } = useTranslation();
  const [rows, setRows] = useState<Row[]>([]);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);

  if (locked) return <p className="muted">{t("imports.drop.locked")}</p>;

  function add(files: FileList | File[] | null) {
    const added = [...(files ?? [])].map((file): Row => ({
      // The id doubles as the upload's Idempotency-Key, so sending the same row again is safe.
      id: crypto.randomUUID(), file, ax: null, distributor: null, state: ACCEPTED.test(file.name) ? "listed" : "wrong_type",
    }));
    setRows((old) => [...old, ...added]);
  }

  const change = (id: string, patch: Partial<Row>) =>
    setRows((old) => old.map((r) => (r.id === id ? { ...r, ...patch } : r)));

  async function send() {
    setBusy(true);
    for (const row of rows.filter((r) => SENDABLE.includes(r.state))) {
      change(row.id, { state: "sending", message: undefined });
      const outcome = await upload(row.file, period, row.ax, row.id, row.ax ? null : row.distributor);
      if (outcome.ok) {
        change(row.id, { state: "sent", batchId: outcome.batchId });
        onUploaded(outcome.batchId);
      } else if (outcome.message === null) change(row.id, { state: "unreachable" });
      else {
        change(row.id, { state: "refused", message: outcome.message });
        onRefused?.();
      }
    }
    setBusy(false);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    add(event.dataTransfer.files);
  }

  const offered = distributors.filter((d) => !d.removed);
  const waiting = rows.filter((r) => SENDABLE.includes(r.state)).length;
  const choosing = offered.length > 0 && waiting > 0; // once sent, the month's files say whose a file is
  const stateText = (r: Row): ReactNode => {
    switch (r.state) {
      case "sent": return sent && r.batchId !== undefined ? sent(r.batchId) : t("imports.drop.sent");
      case "refused": return <span className="error">{r.message || t("imports.drop.refused")}</span>;
      case "unreachable": return <span className="error">{t("common.unreachable")}</span>;
      case "wrong_type": return <span className="error">{t("imports.drop.wrongType")}</span>;
      default: return t(`imports.drop.${r.state}`);
    }
  };

  return (
    <section className="drop">
      <label className={dragging ? "dropzone over" : "dropzone"}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)} onDrop={drop}>
        <span>{t("imports.drop.hint")}</span>
        <input type="file" multiple accept=".xlsx,.csv" className="sr-only"
          onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
      </label>
      {rows.length > 0 && (
        <TableBox label={t("imports.drop.file")}><table className="grid">
          <thead>
            <tr>
              <th>{t("imports.drop.file")}</th>{choosing && <th>{t("imports.distributor.title")}</th>}<th>{t("imports.drop.size")}</th><th>{t("imports.drop.state")}</th>
              <th><span className="sr-only">{t("common.actions")}</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>
                  {r.file.name}
                  {/\.csv$/i.test(r.file.name) && SENDABLE.includes(r.state) && (
                    <select className="inline" aria-label={t("imports.drop.line", { name: r.file.name })}
                      value={r.ax ?? ""}
                      onChange={(e) => change(r.id, { ax: (e.target.value || null) as AxEntity | null })}>
                      <option value="">{t("imports.drop.notAx")}</option>
                      <option value="41">{t("imports.drop.ax41")}</option>
                      <option value="49">{t("imports.drop.ax49")}</option>
                    </select>
                  )}
                </td>
                {choosing && (
                  <td>
                    {SENDABLE.includes(r.state) && !r.ax ? (
                      <>
                        <select aria-label={t("imports.distributor.choose", { name: r.file.name })} value={r.distributor ?? ""} disabled={busy}
                          onChange={(e) => change(r.id, { distributor: Number(e.target.value) || null })}>
                          <option value="">{t("imports.distributor.none")}</option>
                          {offered.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                        </select>
                        <small className="muted" aria-hidden="true"> {t("imports.distributor.hint")}</small>
                      </>
                    ) : null}
                  </td>
                )}
                <td>{formatNumber(Math.max(1, Math.round(r.file.size / 1024)))} KB</td>
                <td>{stateText(r)}</td>
                <td>
                  {r.state !== "sending" && r.state !== "sent" && (
                    <button type="button" className="link" disabled={busy}
                      onClick={() => setRows((old) => old.filter((x) => x.id !== r.id))}>
                      {t("imports.drop.remove", { name: r.file.name })}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></TableBox>
      )}
      {waiting > 0 && (
        <button type="button" disabled={busy} onClick={() => void send()}>
          {t("imports.drop.send", { count: waiting })}
        </button>
      )}
    </section>
  );
}
