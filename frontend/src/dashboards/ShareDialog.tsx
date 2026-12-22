import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import type { Grantees } from "./api";

type Share = components["schemas"]["ShareOut"];

/** Who an own dashboard is shared with (read-only), and adding or taking back a person or a role. */
export function ShareDialog({ id, name, onClose }: { id: number; name: string; onClose: () => void }) {
  const { t } = useTranslation();
  const [shares, setShares] = useState<Share[] | null>(null);
  const [grantees, setGrantees] = useState<Grantees | null>(null);
  const [pick, setPick] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    api.GET("/api/v1/dashboards/{dashboard_id}/shares", { params: { path: { dashboard_id: id } } }).then(
      ({ data, error: e }) => live && (data ? setShares(data) : setError(problemTitle(e, t("common.unreachable")))),
      () => live && setError(t("common.unreachable")),
    );
    api.GET("/api/v1/dashboards/grantees").then(
      ({ data }) => live && data && setGrantees(data),
      () => live && setError(t("common.unreachable")),
    );
    return () => {
      live = false;
    };
  }, [id, t]);

  const label = (s: Share) => s.grantee_role !== null
    ? t("dashboards.share.role", { role: grantees?.roles.find((r) => r.code === s.grantee_role)?.name ?? s.grantee_role })
    : grantees?.users.find((u) => u.id === s.grantee_user_id)?.display_name ?? `#${s.grantee_user_id}`;
  const first = grantees ? (grantees.users[0] ? `user:${grantees.users[0].id}` : grantees.roles[0] ? `role:${grantees.roles[0].code}` : "") : "";
  const chosen = pick || first;

  async function share() {
    setError(null);
    const [kind, value = ""] = chosen.split(":");
    const body = kind === "user" ? { user_id: Number(value) } : { role: value };
    try {
      const { data, error: e } = await api.POST("/api/v1/dashboards/{dashboard_id}/shares", { params: { path: { dashboard_id: id } }, body });
      if (data) setShares((s) => [...(s ?? []), data]);
      else setError(problemTitle(e, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    }
  }

  async function unshare(s: Share) {
    setError(null);
    try {
      const { response, error: e } = await api.DELETE("/api/v1/dashboards/{dashboard_id}/shares/{share_id}", {
        params: { path: { dashboard_id: id, share_id: s.id } },
      });
      if (response.ok) setShares((all) => (all ?? []).filter((x) => x.id !== s.id));
      else setError(problemTitle(e, t("common.unreachable")));
    } catch {
      setError(t("common.unreachable"));
    }
  }

  return (
    <section className="panel share-dialog" aria-label={t("dashboards.share.title", { name })}>
      <h2>{t("dashboards.share.title", { name })}</h2>
      <p className="muted">{t("dashboards.share.readOnly")}</p>
      {shares === null ? <p className="muted">{t("common.loading")}</p> : shares.length === 0 ? (
        <p className="muted">{t("dashboards.share.nobody")}</p>
      ) : (
        <ul aria-label={t("dashboards.share.with")}>
          {shares.map((s) => (
            <li key={s.id}>
              <span>{label(s)}</span>{" "}
              <button type="button" onClick={() => void unshare(s)} aria-label={t("dashboards.share.stop", { who: label(s) })}>
                {t("dashboards.share.stopShort")}
              </button>
            </li>
          ))}
        </ul>
      )}
      {grantees && (
        <div className="row">
          <label>{t("dashboards.share.pick")}
            <select value={chosen} onChange={(e) => setPick(e.target.value)}>
              <optgroup label={t("dashboards.share.people")}>
                {grantees.users.map((u) => <option key={u.id} value={`user:${u.id}`}>{u.display_name}</option>)}
              </optgroup>
              <optgroup label={t("dashboards.share.roles")}>
                {grantees.roles.map((r) => <option key={r.code} value={`role:${r.code}`}>{r.name}</option>)}
              </optgroup>
            </select>
          </label>
          <button type="button" onClick={() => void share()} disabled={!chosen}>{t("dashboards.edit.add")}</button>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <button type="button" onClick={onClose}>{t("dashboards.share.close")}</button>
    </section>
  );
}
