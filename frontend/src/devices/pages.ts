import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { components, operations } from "../api/schema";
import { PAGE } from "../analysis/fetch";
import type { LoadStatus } from "../analysis/table";
import { DIMENSIONS } from "../route";

export type Device = components["schemas"]["DeviceOut"];
type Query = NonNullable<operations["run_devices_api_v1_runs__run_id__devices_get"]["parameters"]["query"]>;

type State = { key: string; rows: Device[]; cursor: string | null; done: boolean; status: LoadStatus };

/** A run's devices for the address's filters, a page at a time: `more()` asks for the next one. */
export function useDevicePages(runId: number | undefined, filters: Record<string, string>) {
  const query: Record<string, string> = {};
  for (const d of DIMENSIONS) if (filters[d]) query[d] = filters[d];
  const key = runId === undefined ? "" : `${runId}?${new URLSearchParams(query)}`;

  const [state, setState] = useState<State>({ key: "", rows: [], cursor: null, done: false, status: "noRun" });
  const now = useRef({ key, pending: false, state });
  now.current.key = key;
  now.current.state = state;

  const fetchPage = useCallback(async (forKey: string, run: number, q: Record<string, string>, cursor: string | null) => {
    now.current.pending = true;
    try {
      const { data, response } = await api.GET("/api/v1/runs/{run_id}/devices", {
        params: { path: { run_id: run }, query: { ...q, cursor: cursor ?? undefined, limit: PAGE } as Query },
      });
      if (now.current.key !== forKey) return;
      if (!data) {
        const status: LoadStatus = response.status === 409 ? "noResults" : "error";
        setState((s) => ({ ...s, key: forKey, status }));
        return;
      }
      setState((s) => ({
        key: forKey, rows: cursor === null ? data.items : [...s.rows, ...data.items],
        cursor: data.next_cursor ?? null, done: !data.next_cursor, status: "ready",
      }));
    } catch {
      if (now.current.key === forKey) setState((s) => ({ ...s, key: forKey, status: "error" }));
    } finally {
      if (now.current.key === forKey) now.current.pending = false;
    }
  }, []);

  useEffect(() => {
    if (runId === undefined) return;
    now.current.pending = false;
    void fetchPage(key, runId, query, null);
    // The key holds the run and every filter; the query object is rebuilt each render.
  }, [key, runId, fetchPage]);

  const more = useCallback(() => {
    const { key: k, pending, state: s } = now.current;
    if (runId === undefined || pending || s.key !== k || s.done || s.status !== "ready" || s.cursor === null) return;
    void fetchPage(k, runId, Object.fromEntries(new URLSearchParams(k.split("?")[1])), s.cursor);
  }, [runId, fetchPage]);

  if (runId === undefined) return { rows: [] as Device[], done: true, status: "noRun" as LoadStatus, more };
  if (state.key !== key) return { rows: [] as Device[], done: false, status: "loading" as LoadStatus, more };
  return { rows: state.rows, done: state.done, status: state.status, more };
}
