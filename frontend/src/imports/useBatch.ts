import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";

export type Batch = components["schemas"]["BatchOut"];
export type Issue = components["schemas"]["IssueOut"];

/** Where an import stops moving on its own: the rest needs a person (or is over). */
export const SETTLED = ["needs_review", "ready", "failed", "superseded"];

/** An import, asked again every `everyMs` until it settles; a failed one brings its first
 * issues. Stops when the component goes or the id changes. Requests never overlap: the next
 * one is set up after the answer. */
export function useBatch(id: number | null, everyMs = 2000): { batch?: Batch; issues?: Issue[]; error?: "gone" | "unreachable" } {
  const [state, setState] = useState<{ batch?: Batch; issues?: Issue[]; error?: "gone" | "unreachable" }>({});

  useEffect(() => {
    setState({});
    if (id === null) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;

    async function ask() {
      try {
        const { data, response } = await api.GET("/api/v1/imports/{batch_id}", { params: { path: { batch_id: id! } } });
        if (!live) return;
        if (!data) {
          if (response.status === 404) return setState({ error: "gone" });
          setState((s) => ({ ...s, error: "unreachable" }));
        } else if (SETTLED.includes(data.status)) {
          let issues: Issue[] | undefined;
          if (data.status === "failed") {
            const answer = await api.GET("/api/v1/imports/{batch_id}/issues", {
              params: { path: { batch_id: id! }, query: { limit: 20 } },
            });
            issues = answer.data?.items;
          }
          if (live) setState({ batch: data, issues });
          return;
        } else setState({ batch: data });
      } catch {
        if (!live) return;
        setState((s) => ({ ...s, error: "unreachable" }));
      }
      timer = setTimeout(() => void ask(), everyMs);
    }

    void ask();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id, everyMs]);

  return state;
}
