import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { Drawer } from "../analysis/Drawer";
import { useLeaveGuard } from "../leaveGuard";
import { parseRoute, useRoute } from "../route";
import { loadDashboard, saveDashboard, useWidgetData, type Loaded, type Widget, type WidgetType } from "./api";
import { DashboardActions } from "./DashboardActions";
import { DashboardGrid, type Step } from "./DashboardGrid";
import { useDraft } from "./draft";
import { dashboardsChanged } from "./events";
import { ShareDialog } from "./ShareDialog";
import { EditTools } from "./EditTools";
import { Gallery, type Start } from "./Gallery";
import { add, duplicate, move, pack, place, remove, resize } from "./layout";
import { useRegistry } from "./registry";
import { SettingsPanel } from "./SettingsPanel";
import { WidgetSettings } from "./WidgetSettings";
import { widgetName } from "./widgets/common";
import { MOST_ROWS } from "./widgets/MeasureWidget";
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
  const edit = useDraft();
  const draft = edit.widgets; // null: not editing
  const [gallery, setGallery] = useState(false);
  const [expanded, setExpanded] = useState<Set<string>>(new Set()); // widgets asked for every row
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
    edit.stop();
    setSettingsOf(null);
    setGallery(false);
    setExpanded(new Set());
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

  const registry = useRegistry(editable);
  const saved = useMemo(() => (loaded?.ok ? loaded.dashboard.layout.widgets : []), [loaded]);
  const widgets = draft ?? saved;
  const asked = useMemo(
    () => widgets.map((w) => (expanded.has(w.id) ? { ...w, config: { ...w.config, limit: MOST_ROWS } } : w)), [widgets, expanded],
  );
  const data = useWidgetData(route.run, asked);
  const dirty = draft !== null && JSON.stringify(draft) !== JSON.stringify(saved);
  // Another month or run of the same dashboard keeps the changes, so it does not ask.
  const sameDashboard = useCallback((hash: string) => {
    const to = parseRoute(hash);
    return to.screen === "dashboards" && to.rest === route.rest;
  }, [route.rest]);
  useLeaveGuard(dirty, t("dashboards.edit.unsaved"), sameDashboard);
  // A widget just added or opened is brought into view.
  useEffect(() => {
    if (settingsOf) document.getElementById(`widget-${settingsOf}`)?.scrollIntoView?.({ block: "nearest" });
  }, [settingsOf]);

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
    edit.start(saved);
    setProblem(null);
  }

  // Packed here, as the grid would draw it, so that the draft never waits for the grid's answer.
  const change = (f: (widgets: Widget[]) => Widget[], tag?: string) => edit.change((d) => pack(f(d)), tag);

  function step(widgetId: string, s: Step) {
    change((d) => {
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
    // Before the address changes: until React has redrawn, the leave question still stands.
    flushSync(done);
    if (answer.dashboard.id !== dashboard.id) {
      go({ rest: `/${answer.dashboard.id}` }); // the user's own copy of the default
      dashboardsChanged();
    } else setLoaded(answer);
  }

  async function reload() {
    const answer = await loadDashboard(dashboard.id);
    if (shown.current !== dashboard.id) return;
    setLoaded(answer);
    done();
    setProblem(null);
  }

  function done() {
    edit.stop();
    setSettingsOf(null);
    setGallery(false);
  }

  function cancel() {
    done();
    setProblem(null);
  }

  function addFrom(start: Start) {
    const next = place(draft ?? [], start);
    change(() => next);
    setGallery(false);
    setSettingsOf(next.at(-1)!.id);
  }

  /** Several at once are one step for undo. */
  function addAll(starts: Start[]) {
    change((d) => starts.reduce((all, start) => place(all, start), d));
    setGallery(false);
  }

  /** Closes the settings and gives focus back to the button of the widget they were of. */
  function closeSettings() {
    const id = `settings-${settingsOf}`;
    setSettingsOf(null);
    requestAnimationFrame(() => document.getElementById(id)?.focus());
  }

  const open = draft?.find((w) => w.id === settingsOf);
  const typeOf = (w: Widget) => catalogue.find((c) => c.name === w.type && c.version === w.version);

  const hasSettings = (w: Widget) => !!typeOf(w) || (registry !== null && w.type === "measure");
  function openSettings(w: Widget) {
    setGallery(false);
    setSettingsOf(w.id);
  }

  function configure(id: string, config: Record<string, unknown>, tag?: string) {
    change((d) => d.map((x) => (x.id === id ? { ...x, config } : x)), tag);
  }

  /** The widget with the settings its answer on screen was for, so that an old number never stands
   * under a new name. A title is the reader's own, and shows at once. */
  function shownAs(w: Widget): Widget {
    const answered = data.answered(w.id);
    return answered ? { ...w, config: w.type === "measure" ? { ...answered, title: w.config?.title } : answered } : w;
  }

  return (
    <section className={gallery || open ? "dashboard with-side" : "dashboard"}>
      <div className="dashboard-head">
        <h1>{dashboard.name}</h1>
        {draft === null ? (
          <>
            {dashboard.editable && <button type="button" onClick={startEditing}>{t("dashboards.edit.edit")}</button>}
            <DashboardActions key={dashboard.id} dashboard={dashboard} etag={loaded.etag} meId={me.id} permissions={me.permissions}
              onShare={() => setSharing(true)}
              onCopied={(copy) => { go({ rest: `/${copy}` }); dashboardsChanged(); }}
              onRenamed={(now) => { setLoaded(now); dashboardsChanged(); }}
              onGone={() => { go({ rest: "" }); setListed((n) => n + 1); dashboardsChanged(); }} />
          </>
        ) : (
          <div className="row edit-bar">
            {registry ? <button type="button" onClick={() => { setSettingsOf(null); setGallery(true); }}>{t("dashboards.gallery.add")}</button> : <>
            <label>{t("dashboards.edit.toAdd")}
              <select value={adding || catalogue[0]?.name || ""} onChange={(e) => setAdding(e.target.value)}>
                {catalogue.map((c) => <option key={c.name} value={c.name}>{t(`dashboards.widget.${c.name}`)}</option>)}
              </select>
            </label>
            <button type="button" disabled={!catalogue.length} onClick={() => {
              const type = catalogue.find((c) => c.name === (adding || catalogue[0]?.name));
              if (type) change((d) => add(d, type.name, type.version));
            }}>{t("dashboards.edit.add")}</button>
            </>}
            <button type="button" className="secondary" disabled={!edit.canUndo} onClick={edit.undo}>{t("dashboards.edit.undo")}</button>
            <button type="button" className="secondary" disabled={!edit.canRedo} onClick={edit.redo}>{t("dashboards.edit.redo")}</button>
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
      {draft !== null && widgets.length > 0 && <p id="arrange-how" className="muted">{t("dashboards.edit.how")}</p>}
      <DashboardGrid widgets={widgets} describedBy="arrange-how" onStep={step}
        onOpen={(widgetId) => { const w = widgets.find((x) => x.id === widgetId); if (w && hasSettings(w)) openSettings(w); }} editing={draft !== null} onChange={(next) => change(() => next)} label={(w) => widgetName(t, w)}
        render={(w) => {
          const name = widgetName(t, w);
          return (
            <>
              {draft !== null && (
                <EditTools name={name} onRemove={() => change((d) => remove(d, w.id))}
                  onDuplicate={() => change((d) => duplicate(d, w.id))} settingsId={`settings-${w.id}`}
                  onSettings={hasSettings(w) ? () => openSettings(w) : undefined} />
              )}
              <WidgetView widget={shownAs(w)} refreshing={data.refreshing(w.id)}
                onMore={() => setExpanded((s) => new Set(s).add(w.id))} result={data.results?.[w.id]} missing={data.error} period={route.period} run={route.run} permissions={me.permissions}
                onRetry={() => data.retry(w.id)} />
            </>
          );
        }} />
      {widgets.length === 0 && <p className="muted">{t("dashboards.screen.empty")}</p>}
      {registry && gallery && <Gallery registry={registry} catalogue={catalogue} run={route.run}
        onAdd={addFrom} onAddAll={addAll} onClose={() => setGallery(false)} />}
      {open && (
        <Drawer key={open.id} side title={t("dashboards.edit.settingsOf", { name: widgetName(t, open) })} onClose={closeSettings}>
          {open.type === "measure" ? registry && (
            <SettingsPanel widget={open} registry={registry} run={route.run} onChange={(config, tag) => configure(open.id, config, tag)} />
          ) : typeOf(open) && (
            <WidgetSettings widget={open} type={typeOf(open)!} name={widgetName(t, open)} picker={registry !== null} run={route.run} onCancel={closeSettings}
              onApply={(config) => { configure(open.id, config); closeSettings(); }} />
          )}
        </Drawer>
      )}
    </section>
  );
}
