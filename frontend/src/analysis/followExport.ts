import { problemTitle } from "../admin/problem";
import { api } from "../api/client";

export type ExportEnd =
  | { at: "ready"; id: number; file: string; rows: number }
  | { at: "failed"; key: "failed" | "refused"; error: string };

/** Waits for an export to finish; null when `wanted` says nobody is waiting any more. */
export async function followExport(id: number, wanted: () => boolean, pollMs: number, unreadable: string): Promise<ExportEnd | null> {
  for (;;) {
    const { data, error } = await api.GET("/api/v1/exports/{export_id}", { params: { path: { export_id: id } } });
    if (!wanted()) return null;
    if (!data) return { at: "failed", key: "failed", error: problemTitle(error, unreadable) };
    if (data.status === "succeeded") return { at: "ready", id, file: data.file_name ?? "", rows: data.rows ?? 0 };
    if (data.status === "failed") return { at: "failed", key: "failed", error: data.error ?? "" };
    await new Promise((r) => setTimeout(r, pollMs));
    if (!wanted()) return null;
  }
}
