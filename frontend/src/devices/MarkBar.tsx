import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { CODES } from "../cases/CasesScreen";

/** As MARK_MAX in backend/app/api/v1/device_marks.py. */
export const MARK_MAX = 5000;
const KEEP = "";
const REMOVE = "-";
type MarkIn = components["schemas"]["MarkIn"];
type Done = components["schemas"]["MarkedOut"];

/** Sets a product, a status or both on the ticked devices, and offers to undo the last change. */
export function MarkBar({ keys, onChanged }: { keys: string[]; onChanged: () => void }) {
  const { t, i18n } = useTranslation();
  const [products, setProducts] = useState<string[] | "error">([]);
  const [product, setProduct] = useState(KEEP);
  const [status, setStatus] = useState(KEEP);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<Done | "undone" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const picking = keys.length > 0;
  const counted = (key: string, count: number) => t(`analysis.mark.${key}`, { count, n: count.toLocaleString(i18n.language) });

  useEffect(() => {
    if (!picking) return;
    let live = true;
    api.GET("/api/v1/device-marks/products").then(
      ({ data }) => { if (live) setProducts(data ?? "error"); },
      () => { if (live) setProducts("error"); },
    );
    return () => { live = false; };
  }, [picking]);

  async function send(call: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await call();
    } catch {
      setError(t("common.unreachable"));
    } finally {
      setBusy(false);
    }
  }

  async function apply() {
    const body: MarkIn = { device_keys: keys };
    if (product !== KEEP) body.product = product === REMOVE ? null : product;
    if (status !== KEEP) body.status = status === REMOVE ? null : (status as MarkIn["status"]);
    if (note.trim()) body.note = note.trim();
    const says = [
      counted("ask", keys.length),
      product !== KEEP && `${t("analysis.mark.product")}: ${product === REMOVE ? t("analysis.mark.remove") : product}`,
      status !== KEEP && `${t("analysis.mark.status")}: ${status === REMOVE ? t("analysis.mark.remove") : t(`cases.codes.${status}`)}`,
      body.status && t("analysis.mark.askCases"),
      t("analysis.mark.labelOnly"),
    ];
    if (!window.confirm(says.filter(Boolean).join("\n"))) return;
    await send(async () => {
      const { data, error: problem } = await api.POST("/api/v1/device-marks", { body });
      if (!data) { setError(problemTitle(problem, t("analysis.mark.failed"))); return; }
      setDone(data);
      setProduct(KEEP);
      setStatus(KEEP);
      setNote("");
      onChanged();
    });
  }

  async function undo(batch: number) {
    await send(async () => {
      const { data, response } = await api.POST("/api/v1/device-marks/{batch_id}/undo", { params: { path: { batch_id: batch } } });
      if (!data) { setError(t(response.status === 409 ? "analysis.mark.undoRefused" : "analysis.mark.failed")); return; }
      setDone("undone");
      onChanged();
    });
  }

  return (
    <>
      {picking && (
        <div className="toolbar mark-bar" role="group" aria-label={t("analysis.mark.title")}>
          <strong>{counted("selected", keys.length)}</strong>
          <label>
            {t("analysis.mark.product")}{" "}
            <select value={product} onChange={(e) => setProduct(e.target.value)}>
              <option value={KEEP}>{t("analysis.mark.keep")}</option>
              {products !== "error" && products.map((p) => <option key={p} value={p}>{p}</option>)}
              <option value={REMOVE}>{t("analysis.mark.remove")}</option>
            </select>
          </label>
          <label>
            {t("analysis.mark.status")}{" "}
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value={KEEP}>{t("analysis.mark.keep")}</option>
              {CODES.map((c) => <option key={c} value={c}>{t(`cases.codes.${c}`)}</option>)}
              <option value={REMOVE}>{t("analysis.mark.remove")}</option>
            </select>
          </label>
          <label>
            {t("analysis.mark.note")}{" "}
            <input type="text" maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button type="button" disabled={busy || keys.length > MARK_MAX || (product === KEEP && status === KEEP)} onClick={() => void apply()}>
            {counted("apply", keys.length)}
          </button>
          {products === "error" && <span className="error">{t("analysis.mark.productsFailed")}</span>}
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <p role="status">
        {done === "undone" && t("analysis.mark.undone")}
        {done && done !== "undone" && (
          <>
            {counted("done", done.devices)} {done.cases > 0 && `${counted("cases", done.cases)} `}
            <button type="button" className="secondary" disabled={busy} onClick={() => void undo(done.batch_id)}>{t("analysis.mark.undo")}</button>
          </>
        )}
      </p>
    </>
  );
}
