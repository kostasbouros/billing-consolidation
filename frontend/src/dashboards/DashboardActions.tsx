import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import { saveDashboard, type Dashboard, type Loaded } from "./api";

/** The longest name the server takes. */
const NAME_MAX = 100;

type Asking = "new" | "rename" | "copy" | "delete" | "reset" | null;

/** New and Copy (anyone who may create dashboards), Rename and Delete (the owner, not a default), Reset (the user's
 * own copy of the default) and Share (the owner of an own dashboard who may share). Delete and
 * Reset ask in the page first. */
export function DashboardActions({ dashboard, etag, meId, permissions, onCopied, onRenamed, onGone, onShare }: {
  dashboard: Dashboard; etag: string; meId: number; permissions: string[];
  onCopied: (id: number) => void; onRenamed: (now: Loaded) => void; onGone: () => void; onShare: () => void;
}) {
  const { t } = useTranslation();
  const [asking, setAsking] = useState<Asking>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const may = (p: string) => permissions.includes(p);
  const mine = dashboard.owner_id === meId;
  const own = dashboard.kind === "own" && mine;
  const myDefault = dashboard.kind === "default" && mine;

  async function call(run: () => Promise<{ ok: boolean; error?: unknown; id?: number }>, then: (id?: number) => void) {
    setError(null);
    try {
      const answer = await run();
      if (answer.ok) {
        setAsking(null);
        then(answer.id);
      } else setError(problemTitle(answer.error, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    }
  }
  const path = { params: { path: { dashboard_id: dashboard.id } } };

  function copy(e: FormEvent) {
    e.preventDefault();
    void call(async () => {
      const { data, error: err } = await api.POST("/api/v1/dashboards/{dashboard_id}/copy", { ...path, body: { name: name.trim() || null } });
      return { ok: !!data, error: err, id: data?.id };
    }, (id) => id !== undefined && onCopied(id));
  }

  function create(e: FormEvent) {
    e.preventDefault();
    void call(async () => {
      const { data, error: err } = await api.POST("/api/v1/dashboards", { body: { name: name.trim(), layout: { widgets: [] } } });
      return { ok: !!data, error: err, id: data?.id };
    }, (id) => id !== undefined && onCopied(id));
  }

  async function rename(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const answer = await saveDashboard(dashboard.id, etag, { name: name.trim() });
    if (answer.ok) {
      setAsking(null);
      onRenamed(answer);
    } else setError(answer.status === 412 ? t("dashboards.edit.stale") : answer.message || t("common.unreachable"));
  }

  return (
    <div className="dashboard-actions">
      <div className="row">
        {may("dashboards:create") && (
          <button type="button" className="secondary" onClick={() => { setName(""); setAsking("new"); }}>{t("dashboards.actions.new")}</button>
        )}
        {own && <button type="button" className="secondary" onClick={() => { setName(dashboard.name); setAsking("rename"); }}>{t("dashboards.actions.rename")}</button>}
        {may("dashboards:create") && (
          <button type="button" className="secondary" onClick={() => { setName(t("dashboards.actions.copyName", { name: dashboard.name }).slice(0, NAME_MAX)); setAsking("copy"); }}>
            {t("dashboards.actions.copy")}
          </button>
        )}
        {own && may("dashboards:share") && <button type="button" className="secondary" onClick={onShare}>{t("dashboards.actions.share")}</button>}
        {own && <button type="button" className="secondary" onClick={() => setAsking("delete")}>{t("dashboards.actions.delete")}</button>}
        {myDefault && <button type="button" className="secondary" onClick={() => setAsking("reset")}>{t("dashboards.actions.reset")}</button>}
      </div>
      {(asking === "new" || asking === "rename") && (
        <form className="row" onSubmit={asking === "new" ? create : (e) => void rename(e)}>
          <label>{t(asking === "new" ? "dashboards.actions.newName" : "dashboards.actions.renameLabel")}
            <input value={name} maxLength={NAME_MAX} required pattern=".*\S.*" autoFocus onChange={(e) => setName(e.target.value)} />
          </label>
          <button type="submit">{t(asking === "new" ? "dashboards.actions.create" : "common.save")}</button>
          <button type="button" className="secondary" onClick={() => setAsking(null)}>{t("common.cancel")}</button>
        </form>
      )}
      {asking === "copy" && (
        <form className="row" onSubmit={copy}>
          <label>{t("dashboards.actions.copyNameLabel")}
            <input value={name} maxLength={NAME_MAX} onChange={(e) => setName(e.target.value)} />
          </label>
          <button type="submit">{t("dashboards.actions.makeCopy")}</button>
          <button type="button" className="secondary" onClick={() => setAsking(null)}>{t("common.cancel")}</button>
        </form>
      )}
      {asking === "delete" && (
        <div role="group" aria-label={t("dashboards.actions.deleteAsk", { name: dashboard.name })} className="row confirm">
          <span>{t("dashboards.actions.deleteAsk", { name: dashboard.name })} {t("dashboards.actions.noUndo")}</span>
          <button type="button" onClick={() => void call(async () => {
            const { response, error: err } = await api.DELETE("/api/v1/dashboards/{dashboard_id}", path);
            return { ok: response.ok, error: err };
          }, onGone)}>{t("dashboards.actions.delete")}</button>
          <button type="button" className="secondary" onClick={() => setAsking(null)}>{t("common.cancel")}</button>
        </div>
      )}
      {asking === "reset" && (
        <div role="group" aria-label={t("dashboards.actions.resetAsk")} className="row confirm">
          <span>{t("dashboards.actions.resetAsk")} {t("dashboards.actions.resetWhat")}</span>
          <button type="button" onClick={() => void call(async () => {
            const { response, error: err } = await api.POST("/api/v1/dashboards/{dashboard_id}/reset", path);
            return { ok: response.ok, error: err };
          }, onGone)}>{t("dashboards.actions.resetShort")}</button>
          <button type="button" className="secondary" onClick={() => setAsking(null)}>{t("common.cancel")}</button>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  );
}
