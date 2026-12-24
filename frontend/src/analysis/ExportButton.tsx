import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { problemTitle } from "../admin/problem";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { followExport, type ExportEnd } from "./followExport";

type Me = components["schemas"]["Me"];
type ExportIn = components["schemas"]["ExportIn"];
export type ExportView = NonNullable<ExportIn["view"]>;
type Region = NonNullable<ExportIn["region"]>;

type State = { at: "idle" } | { at: "waiting" } | ExportEnd;

/** Export one view of a run (csv) or its workbook (xlsx, view null), then offer the download. */
export function ExportButton({ me, runId, format, view, pollMs = 2000 }: {
  me: Me; runId: number; format: ExportIn["format"]; view: ExportView | null; pollMs?: number;
}) {
  const { t } = useTranslation();
  const [region, setRegion] = useState<Region>("greece");
  const [state, setState] = useState<State>({ at: "idle" });
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  if (!me.permissions.includes("exports:create")) return null;

  async function start() {
    setState({ at: "waiting" });
    try {
      const { data, error } = await api.POST("/api/v1/runs/{run_id}/exports", {
        params: { path: { run_id: runId } }, body: { format, view, region },
      });
      if (!alive.current) return;
      if (!data) return setState({ at: "failed", key: "refused", error: problemTitle(error, "") });
      const end = await followExport(data.export_id, () => alive.current, pollMs, t("analysis.error"));
      if (end) setState(end);
    } catch {
      if (alive.current) setState({ at: "failed", key: "refused", error: t("common.unreachable") });
    }
  }

  return (
    <div className="export">
      <label>
        {t("analysis.export.region")}{" "}
        <select value={region} onChange={(e) => setRegion(e.target.value as Region)}>
          {(["greece", "international", "all"] as const).map((r) => (
            <option key={r} value={r}>{t(`analysis.export.regions.${r}`)}</option>
          ))}
        </select>
      </label>
      <button type="button" className="secondary" disabled={state.at === "waiting"} onClick={() => void start()}>
        {t("analysis.export.button")}
      </button>
      <span role="status">
        {state.at === "waiting" && t("analysis.export.preparing")}
        {state.at === "ready" && (
          <a href={`/api/v1/exports/${state.id}/download`}>{t("analysis.export.ready", { file: state.file, count: state.rows })}</a>
        )}
        {state.at === "failed" && <span className="error">{t(`analysis.export.${state.key}`, { error: state.error })}</span>}
      </span>
    </div>
  );
}
