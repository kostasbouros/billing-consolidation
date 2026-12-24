import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { useRoute } from "../route";
import { loadDashboard, saveDashboard, useWidgetData, type Loaded, type Widget, type WidgetType } from "./api";
import { DashboardActions } from "./DashboardActions";
import { DashboardGrid } from "./DashboardGrid";
import { dashboardsChanged } from "./events";
import { ShareDialog } from "./ShareDialog";
import { EditTools, type Step } from "./EditTools";
import { add, move, remove, resize } from "./layout";
import { WidgetSettings } from "./WidgetSettings";
import { widgetName } from "./widgets/common";
import { dashboardName } from "./names";
import { WidgetView } from "./widgets/WidgetView";

type Me = components["schemas"]["Me"];

/** "#/dashboards/7" names a dashboard; "#/dashboards" is the user's default (their own copy of
 * it if they saved one). */
function idIn(rest: string): number | null | "bad" {
  if (rest === "") return null;
  const m = /^\/([1-9]\d*)$/.exec(rest);
  return m ? Number(m[1]) : "bad";
}

type Problem = { stale: true } | { stale: false; message: string };

export function DashboardScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [route, go] = useRoute();
  const may = (p: string) => me.permissions.includes(p);
  const named = idIn(route.rest);
  const [defaultId, setDefaultId] = useState<number | "none" | "unreachable" | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [draft, setDraft] = useState<Widget[] | null>(null); // null: not editing
  const [catalogue, setCatalogue] = useState<WidgetType[]>([]);
  const [adding, setAdding] = useState("");
  const [settingsOf, setSettingsOf] = useState<string | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [saving, setSaving] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [listed, setListed] = useState(0); // bumped to read the list (and so the default) again
  const id = named === null ? (typeof defaultId === "number" ? defaultId : null) : named;
  // The dashboard on screen now: an answer to a save or reload of another one is dropped.
  const shown = useRef(id);
  shown.current = id;

  useEffect(() => {
    if (named !== null || !may("dashboards:read")) return;
    let live = true;
    api.GET("/api/v1/dashboards").then(
      ({ data }) => live && setDefaultId(data ? (data.find((d) => d.kind === "default")?.id ?? "none") : "unreachable"),
      () => live && setDefaultId("unreachable"),
    );
    return () => {
      live = false;
    };
    // The permission list does not change while signed in, so only the address and `listed` are watched.
  }, [named, listed]);

  useEffect(() => {
    if (typeof id !== "number") return;
    let live = true;
    setLoaded(null);
    setDraft(null);
    setProblem(null);
    setSharing(false);
    void loadDashboard(id).then((answer) => live && setLoaded(answer));
    return () => {
      live = false;
    };
  }, [id]);

  const editable = loaded?.ok === true && loaded.dashboard.editable;
  useEffect(() => {
    if (!editable || catalogue.length) return;
    let live = true;
    api.GET("/api/v1/dashboard-widgets").then(({ data }) => live && data && setCatalogue(data), () => undefined);
    return () => {
      live = false;
    };
  }, [editable, catalogue.length]);

  const saved = loaded?.ok ? loaded.dashboard.layout.widgets : [];
  const widgets = draft ?? saved;
  const data = useWidgetData(route.run, widgets);

  if (!may("dashboards:read")) {
    return <section><h1>{t("admin.noAccess")}</h1><p>{t("admin.noAccessWhy")}</p></section>;
  }
  if (named === "bad" || defaultId === "none" || (loaded && !loaded.ok && loaded.status === 404)) {
    return <section><h1>{t("dashboards.screen.notFound")}</h1></section>;
  }
  if (defaultId === "unreachable" || (loaded && !loaded.ok)) {
    return <section><p className="error">{loaded && !loaded.ok && loaded.message ? loaded.message : t("common.unreachable")}</p></section>;
  }
  if (!loaded) return <p className="muted">{t("common.loading")}</p>;
  const dashboard = { ...loaded.dashboard, name: dashboardName(t, loaded.dashboard) };

  function startEditing() {
    setDraft(saved);
    setProblem(null);
  }

  function step(widgetId: string, s: Step) {
    setDraft((d) => {
      if (!d) return d;
      const moved = s.dx || s.dy ? move(d, widgetId, s.dx ?? 0, s.dy ?? 0) : d;
      return s.dw || s.dh ? resize(moved, widgetId, s.dw ?? 0, s.dh ?? 0) : moved;
    });
  }

  async function save() {
    if (!draft || !loaded?.ok) return;
    setSaving(true);
    setProblem(null);
    const answer = await saveDashboard(dashboard.id, loaded.etag, { layout: { widgets: draft } });
    if (shown.current !== dashboard.id) return; // the user opened another dashboard meanwhile
    setSaving(false);
    if (!answer.ok) {
      setProblem(answer.status === 412 ? { stale: true } : { stale: false, message: answer.message || t("common.unreachable") });
      return;
    }
    setDraft(null);
    setSettingsOf(null);
    if (answer.dashboard.id !== dashboard.id) {
      go({ rest: `/${answer.dashboard.id}` }); // the user's own copy of the default
      dashboardsChanged();
    } else setLoaded(answer);
  }

  async function reload() {
    const answer = await loadDashboard(dashboard.id);
    if (shown.current !== dashboard.id) return;
    setLoaded(answer);
    setDraft(null);
    setSettingsOf(null);
    setProblem(null);
  }

  function cancel() {
    setDraft(null);
    setSettingsOf(null);
    setProblem(null);
  }

  const typeOf = (w: Widget) => catalogue.find((c) => c.name === w.type && c.version === w.version);

  return (
    <section className="dashboard">
      <div className="dashboard-head">
        <h1>{dashboard.name}</h1>
        {draft === null ? (
          <>
            {dashboard.editable && <button type="button" onClick={startEditing}>{t("dashboards.edit.edit")}</button>}
            <DashboardActions dashboard={dashboard} meId={me.id} permissions={me.permissions}
              onShare={() => setSharing(true)}
              onCopied={(copy) => { go({ rest: `/${copy}` }); dashboardsChanged(); }}
              onGone={() => { go({ rest: "" }); setListed((n) => n + 1); dashboardsChanged(); }} />
          </>
        ) : (
          <div className="row edit-bar">
            <label>{t("dashboards.edit.toAdd")}
              <select value={adding || catalogue[0]?.name || ""} onChange={(e) => setAdding(e.target.value)}>
                {catalogue.map((c) => <option key={c.name} value={c.name}>{t(`dashboards.widget.${c.name}`)}</option>)}
              </select>
            </label>
            <button type="button" disabled={!catalogue.length} onClick={() => {
              const type = catalogue.find((c) => c.name === (adding || catalogue[0]?.name));
              if (type) setDraft((d) => add(d ?? [], type.name, type.version));
            }}>{t("dashboards.edit.add")}</button>
            <button type="button" onClick={() => void save()} disabled={saving}>{t("common.save")}</button>
            <button type="button" className="secondary" onClick={cancel}>{t("common.cancel")}</button>
          </div>
        )}
      </div>
      {sharing && draft === null && <ShareDialog id={dashboard.id} name={dashboard.name} onClose={() => setSharing(false)} />}
      {problem && (
        <div role="alert" className="error">
          {problem.stale ? (
            <>{t("dashboards.edit.stale")} <button type="button" onClick={() => void reload()}>{t("dashboards.edit.reload")}</button></>
          ) : problem.message}
        </div>
      )}
      {data.error && <p className={data.error === "unreachable" ? "error" : "muted"}>{t(`dashboards.screen.${data.error}`)}</p>}
      <DashboardGrid widgets={widgets} editing={draft !== null} onChange={setDraft} label={(w) => widgetName(t, w)}
        render={(w) => {
          const name = widgetName(t, w);
          const type = typeOf(w);
          return (
            <>
              {draft !== null && (
                <EditTools name={name} onStep={(s) => step(w.id, s)} onRemove={() => setDraft((d) => d && remove(d, w.id))}
                  onSettings={type ? () => setSettingsOf(w.id) : undefined} />
              )}
              {draft !== null && settingsOf === w.id && type ? (
                <WidgetSettings widget={w} type={type} name={name} onCancel={() => setSettingsOf(null)}
                  onApply={(config) => {
                    setDraft((d) => d && d.map((x) => (x.id === w.id ? { ...x, config } : x)));
                    setSettingsOf(null);
                  }} />
              ) : (
                <WidgetView widget={w} result={data.results?.[w.id]} missing={data.error} period={route.period} run={route.run} permissions={me.permissions}
                  onRetry={() => data.retry(w.id)} />
              )}
            </>
          );
        }} />
    </section>
  );
}
