import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { components, operations } from "../api/schema";
import { PAGE } from "../analysis/fetch";
import type { LoadStatus } from "../analysis/table";
import { blanksOf, DIMENSIONS, isColumn, type DeviceList } from "../route";

export type Device = components["schemas"]["DeviceOut"];
type Query = NonNullable<operations["run_devices_api_v1_runs__run_id__devices_get"]["parameters"]["query"]>;

type State = { gen: number; key: string; rows: Device[]; cursor: string | null; done: boolean; status: LoadStatus };

/** A run's devices for the address's filters, a page at a time: `more()` asks for the next one,
 * and after a failed page asks for it again. Each run and filter set is a new load with its own
 * number; an answer for an older load is dropped, even when the filters come back to the same. */
export function useDevicePages(runId: number | undefined, filters: Record<string, string>, list?: DeviceList, version = 0) {
  const query: Record<string, string> = {};
  for (const d of [...DIMENSIONS, "unexplained_group", "category", "blank"]) if (filters[d]) query[d] = filters[d];
  for (const key of Object.keys(filters).filter(isColumn).sort()) if (filters[key]) query[key] = filters[key];
  if (list) query.list = list;
  // A new version is a new load of the same list, after a change to its devices.
  const key = runId === undefined ? "" : `${runId}?${new URLSearchParams(query)}#${version}`;

  const [state, setState] = useState<State>({ gen: 0, key: "", rows: [], cursor: null, done: false, status: "loading" });
  const load = useRef({ gen: 0, key, run: runId, query, pending: false });
  const latest = useRef(state);
  latest.current = state;

  const fetchPage = useCallback(async (gen: number, cursor: string | null) => {
    const { run, query, key: forKey } = load.current;
    const q = Object.fromEntries(Object.entries(query).filter(([k]) => !isColumn(k)));
    const field = Object.entries(query).filter(([k]) => isColumn(k)).map(([k, v]) => `${k}=${v}`);
    if (run === undefined) return;
    load.current.pending = true;
    const current = () => load.current.gen === gen;
    try {
      const { data, response } = await api.GET("/api/v1/runs/{run_id}/devices", {
        params: { path: { run_id: run }, query: { ...q, field, blank: blanksOf(q), cursor: cursor ?? undefined, limit: PAGE } as Query },
      });
      if (!current()) return;
      if (!data) {
        const status: LoadStatus = response.status === 409 ? "noResults" : "error";
        // A failed first page shows nothing; a failed later page keeps what came before.
        setState((s) => (cursor === null ? { gen, key: forKey, rows: [], cursor: null, done: true, status } : { ...s, status }));
        return;
      }
      setState((s) => ({
        gen, key: forKey, rows: cursor === null ? data.items : [...s.rows, ...data.items],
        cursor: data.next_cursor ?? null, done: !data.next_cursor, status: "ready",
      }));
    } catch {
      if (current()) setState((s) => (cursor === null ? { gen, key: forKey, rows: [], cursor: null, done: true, status: "error" } : { ...s, status: "error" }));
    } finally {
      if (current()) load.current.pending = false;
    }
  }, []);

  useEffect(() => {
    const gen = load.current.gen + 1;
    load.current = { gen, key, run: runId, query, pending: false };
    if (runId !== undefined) void fetchPage(gen, null);
    // The key holds the run and every filter; the query object is rebuilt each render.
  }, [key, fetchPage]);

  const more = useCallback(() => {
    const { gen, pending } = load.current;
    const s = latest.current;
    if (pending || s.gen !== gen || s.done || s.cursor === null || s.rows.length === 0) return;
    if (s.status !== "ready" && s.status !== "error") return;
    void fetchPage(gen, s.cursor);
  }, [fetchPage]);

  if (runId === undefined) return { rows: [] as Device[], done: true, status: "noRun" as LoadStatus, more };
  // Until the current load answers, show nothing: the key is checked as the screen draws, the
  // load number once the request is under way.
  if (state.key !== key || state.gen !== load.current.gen) return { rows: [] as Device[], done: false, status: "loading" as LoadStatus, more };
  return { rows: state.rows, done: state.done, status: state.status, more };
}
