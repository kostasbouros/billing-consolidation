import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { blanksOf, isColumn } from "../route";
import { followExport, type ExportEnd } from "./followExport";
import type { Column } from "./table";

type Me = components["schemas"]["Me"];
type ListExportIn = components["schemas"]["ListExportIn"];
export type ListName = ListExportIn["list"];

type State = { at: "idle" } | { at: "waiting" } | ExportEnd;

/** The rows as tab-separated text, which Excel and Sheets paste into cells. */
export function asTsv<T>(columns: Column<T>[], rows: T[]): string {
  const clean = (v: string | number | null) => {
    const text = String(v ?? "").replace(/[\t\r\n]+/g, " ");
    // A pasted cell that starts like this would run as a formula.
    return /^[=+\-@]/.test(text) && typeof v !== "number" ? `'${text}` : text;
  };
  return [columns.map((c) => clean(c.label)), ...rows.map((r) => columns.map((c) => clean(c.text ? c.text(r) : c.value(r))))]
    .map((cells) => cells.join("\t")).join("\n");
}

/** Copy and Excel for the list behind a team KPI, for those with lists:export. Excel holds what
 * the server lists; `narrowed` says the screen shows fewer rows than that, so it waits. */
export function ListDownload<T>({ me, runId, list, filters, columns, rows, ready, narrowed = false, pollMs = 2000 }: {
  me: Me; runId: number; list: ListName; filters?: Record<string, string>; columns: Column<T>[]; rows: T[];
  ready: boolean; narrowed?: boolean; pollMs?: number;
}) {
  const { t } = useTranslation();
  const [state, setState] = useState<State>({ at: "idle" });
  const [copied, setCopied] = useState<number | "failed" | null>(null);
  const wanted = JSON.stringify([runId, list, filters]);
  // An answer for another list, month or filter is dropped.
  const now = useRef<string | null>(wanted);
  useEffect(() => {
    now.current = wanted;
    setState({ at: "idle" });
    return () => { now.current = null; };
  }, [wanted]);
  useEffect(() => setCopied(null), [wanted, rows.length]);

  if (!me.permissions.includes("lists:export")) return null;

  async function copy() {
    try {
      await navigator.clipboard.writeText(asTsv(columns, rows));
      setCopied(rows.length);
    } catch {
      setCopied("failed");
    }
  }

  async function download() {
    const blank = blanksOf(filters ?? {});
    const given = Object.entries(filters ?? {});
    const fields = Object.fromEntries(given.filter(([k]) => isColumn(k)));
    const body = { ...Object.fromEntries(given.filter(([k]) => !isColumn(k))), ...(blank.length ? { blank } : {}),
      ...(Object.keys(fields).length ? { fields } : {}) };
    const mine = () => now.current === wanted;
    setState({ at: "waiting" });
    try {
      const { data, error } = await api.POST("/api/v1/runs/{run_id}/list-exports", {
        params: { path: { run_id: runId } }, body: { list, filters: body } as ListExportIn,
      });
      if (!mine()) return;
      if (!data) return setState({ at: "failed", key: "refused", error: problemTitle(error, "") });
      const end = await followExport(data.export_id, mine, pollMs, t("analysis.error"));
      if (end) setState(end);
    } catch {
      if (mine()) setState({ at: "failed", key: "refused", error: t("common.unreachable") });
    }
  }

  return (
    <div className="export">
      <button type="button" className="secondary" disabled={!ready} onClick={() => void copy()}>{t("analysis.list.copy")}</button>
      <button type="button" className="secondary" disabled={!ready || narrowed || state.at === "waiting"} onClick={() => void download()}>
        {t("analysis.list.excel")}
      </button>
      {narrowed && <span className="muted">{t("analysis.list.narrowed")}</span>}
      <span role="status">
        {copied === "failed" && <span className="error">{t("analysis.list.copyFailed")} </span>}
        {typeof copied === "number" && `${t("analysis.list.copied", { count: copied })} `}
        {state.at === "waiting" && t("analysis.export.preparing")}
        {state.at === "ready" && (
          <a href={`/api/v1/exports/${state.id}/download`}>{t("analysis.export.ready", { file: state.file, count: state.rows })}</a>
        )}
        {state.at === "failed" && <span className="error">{t(`analysis.export.${state.key}`, { error: state.error })}</span>}
      </span>
    </div>
  );
}
