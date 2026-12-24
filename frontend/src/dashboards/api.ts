import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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

/** Every widget's data for a run in one call. Asked again only when the run or a widget's type,
 * version or settings change, not when a widget is moved or resized. `retry` asks again for one
 * widget and leaves the others as they are. */
export function useWidgetData(runId: number | undefined, widgets: Widget[]): {
  results?: Record<string, WidgetResult>; error?: WidgetDataError; retry: (id: string) => void;
} {
  const asked = useMemo(
    () => JSON.stringify(widgets.map(({ id, type, version, config }) => ({ id, type, version, config: config ?? {} }))),
    [widgets],
  );
  const [state, setState] = useState<{ results?: Record<string, WidgetResult>; error?: WidgetDataError }>({});
  // What is on screen now: an answer to a retry of anything else is dropped.
  const wanted = `${runId}|${asked}`;
  const now = useRef<string | null>(wanted);
  useEffect(() => {
    now.current = wanted;
    return () => { now.current = null; };
  }, [wanted]);

  useEffect(() => {
    if (runId === undefined) {
      setState({ error: "noRun" });
      return;
    }
    let live = true;
    setState({});
    api.POST("/api/v1/runs/{run_id}/widget-data", {
      params: { path: { run_id: runId } },
      body: { widgets: JSON.parse(asked) },
    }).then(
      ({ data, response }) => {
        if (!live) return;
        if (data) setState({ results: Object.fromEntries(data.results.map((r) => [r.id, r])) });
        else setState({ error: response.status === 409 ? "noResults" : response.status === 404 ? "noRun" : "unreachable" });
      },
      () => live && setState({ error: "unreachable" }),
    );
    return () => {
      live = false;
    };
  }, [runId, asked]);

  const retry = useCallback((id: string) => {
    const widget = (JSON.parse(asked) as { id: string }[]).find((w) => w.id === id);
    if (runId === undefined || !widget) return;
    const put = (r?: WidgetResult) => {
      if (now.current !== wanted) return;
      setState((s) => {
        const results = { ...s.results };
        if (r) results[id] = r;
        else delete results[id];
        return { results };
      });
    };
    const failed: WidgetResult = { id, status: "error", data: null };
    put();
    api.POST("/api/v1/runs/{run_id}/widget-data", {
      params: { path: { run_id: runId } }, body: { widgets: [widget] as never },
    }).then(({ data }) => put(data?.results[0] ?? failed), () => put(failed));
  }, [runId, asked, wanted]);

  return { ...state, retry };
}
