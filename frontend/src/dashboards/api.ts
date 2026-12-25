import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Schemas = components["schemas"];
export type Widget = Schemas["Widget"];
export type Dashboard = Omit<Schemas["DashboardOut"], "layout"> & { layout: { widgets: Widget[] } };
export type WidgetType = Schemas["WidgetTypeOut"];
export type WidgetResult = Schemas["WidgetResult"];
export type Grantees = Schemas["GranteesOut"];

/** A dashboard with the version tag a save must send back, or why there is none. */
export type Loaded = { ok: true; dashboard: Dashboard; etag: string } | { ok: false; status: number; message: string };

function answer(data: unknown, error: unknown, response: Response | undefined): Loaded {
  if (data && response) return { ok: true, dashboard: data as Dashboard, etag: response.headers.get("ETag") ?? "" };
  return { ok: false, status: response?.status ?? 0, message: problemTitle(error, "") };
}

export async function loadDashboard(id: number): Promise<Loaded> {
  try {
    const { data, error, response } = await api.GET("/api/v1/dashboards/{dashboard_id}", {
      params: { path: { dashboard_id: id } },
    });
    return answer(data, error, response);
  } catch {
    return { ok: false, status: 0, message: "" };
  }
}

/** Saves with If-Match: a 412 means someone else saved since `etag` was read. Saving the system
 * default without the right to edit it answers with the user's new personal copy (a new id). */
export async function saveDashboard(
  id: number, etag: string, patch: { name?: string; layout?: { widgets: Widget[] } },
): Promise<Loaded> {
  try {
    const { data, error, response } = await api.PATCH("/api/v1/dashboards/{dashboard_id}", {
      params: { path: { dashboard_id: id }, header: { "if-match": etag } },
      body: patch,
    });
    return answer(data, error, response);
  } catch {
    return { ok: false, status: 0, message: "" };
  }
}

export type WidgetDataError = "noRun" | "noResults" | "unreachable";

/** What is asked about a widget: not its place, nor the title someone gave a measure. A split by
 * category has names in two languages, and the server sorts by the one asked for. */
type Asked = Pick<Widget, "id" | "type" | "version"> & { config: Record<string, unknown>; language?: "el" | "en" };
function askedOf({ id, type, version, config }: Widget, language: "el" | "en"): Asked {
  const about: Record<string, unknown> = { ...config };
  if (type === "measure") delete about.title;
  const named = type === "measure" && about.break_down_by === "category";
  return { id, type, version, config: about, ...(named ? { language } : {}) };
}

type Answered = { key: string; config: Record<string, unknown>; result: WidgetResult };
type State = { run?: number; held: Record<string, Answered>; error?: WidgetDataError };
/** How long to wait after a change, so that typing or trying choices asks once. */
const SETTLE_MS = 300;

/** Every widget's data for a run in one call. After that, only a widget whose type, version or
 * settings changed is asked again; until its answer comes, the old one stays and `refreshing` says
 * so, with the settings it answered in `answered`. An answer to an earlier choice is dropped.
 * `retry` asks again for one widget. */
export function useWidgetData(runId: number | undefined, widgets: Widget[]): {
  results?: Record<string, WidgetResult>; error?: WidgetDataError; retry: (id: string) => void;
  refreshing: (id: string) => boolean; answered: (id: string) => Record<string, unknown> | undefined;
} {
  const { i18n } = useTranslation();
  const language = i18n.language === "el" ? "el" : "en"; // a language added later shows English names
  const asked = useMemo(() => JSON.stringify(widgets.map((w) => askedOf(w, language))), [widgets, language]);
  const [state, setState] = useState<State>({ held: {} });
  const last = useRef(state);
  function put(next: State) {
    last.current = next;
    setState(next);
  }
  // What is on screen now: an answer to a retry of anything else is dropped.
  const wanted = `${runId}|${asked}`;
  const now = useRef<string | null>(wanted);
  useEffect(() => {
    now.current = wanted;
    return () => { now.current = null; };
  }, [wanted]);

  const hold = useCallback((of: Asked[], results: WidgetResult[]) => {
    const held = { ...last.current.held };
    for (const w of of) {
      const result = results.find((r) => r.id === w.id) ?? { id: w.id, status: "error" as const, data: null };
      held[w.id] = { key: JSON.stringify(w), config: w.config, result };
    }
    return held;
  }, []);

  useEffect(() => {
    if (runId === undefined) {
      put({ held: {}, error: "noRun" });
      return;
    }
    const first = last.current.run !== runId || !!last.current.error;
    if (first) put({ run: runId, held: {} });
    const list = (JSON.parse(asked) as Asked[]).filter((w) => last.current.held[w.id]?.key !== JSON.stringify(w));
    if (list.length === 0) return;
    let live = true;
    const failed = (error: WidgetDataError) => {
      if (!live) return;
      // One widget's refresh that fails must not take the others' numbers away.
      if (error === "unreachable" && !first) put({ run: runId, held: hold(list, []) });
      else put({ run: runId, held: {}, error });
    };
    const ask = () => api.POST("/api/v1/runs/{run_id}/widget-data", {
      params: { path: { run_id: runId } }, body: { widgets: list },
    }).then(
      ({ data, response }) => {
        if (data) {
          if (live) put({ run: runId, held: hold(list, data.results) });
        } else failed(response.status === 409 ? "noResults" : response.status === 404 ? "noRun" : "unreachable");
      },
      () => failed("unreachable"),
    );
    const wait = first ? undefined : setTimeout(() => void ask(), SETTLE_MS);
    if (first) void ask();
    return () => {
      live = false;
      clearTimeout(wait);
    };
  }, [runId, asked, hold]);

  const retry = useCallback((id: string) => {
    const widget = (JSON.parse(asked) as Asked[]).find((w) => w.id === id);
    if (runId === undefined || !widget) return;
    const others = { ...last.current.held };
    delete others[id];
    put({ run: runId, held: others });
    const done = (results: WidgetResult[]) => now.current === wanted && put({ run: runId, held: hold([widget], results) });
    api.POST("/api/v1/runs/{run_id}/widget-data", {
      params: { path: { run_id: runId } }, body: { widgets: [widget] },
    }).then(({ data }) => done(data?.results ?? []), () => done([]));
  }, [runId, asked, wanted, hold]);

  const { held, error } = state;
  const results = useMemo(() => {
    const all = Object.entries(held);
    return all.length ? Object.fromEntries(all.map(([id, h]) => [id, h.result])) : undefined;
  }, [held]);
  const keys = useMemo(() => new Map((JSON.parse(asked) as Asked[]).map((w) => [w.id, JSON.stringify(w)])), [asked]);
  return {
    results, error, retry,
    refreshing: (id) => held[id] !== undefined && held[id].key !== keys.get(id),
    answered: (id) => held[id]?.config,
  };
}
