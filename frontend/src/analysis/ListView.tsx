import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { ExportButton, type ExportView } from "./ExportButton";
import { ListDownload, type ListName } from "./ListDownload";
import { SortableTable } from "./SortableTable";
import { filterRows, useLoadAll, type Column, type LoadStatus, type PageAnswer } from "./table";

type Me = components["schemas"]["Me"];

/** A filter the server applies: a select whose value goes into the request. */
export type ServerFilter = { label: string; values: readonly string[]; name: (value: string) => string };

export type ListSpec<T> = {
  caption: string;
  columns: Column<T>[];
  rowKey: (row: T) => string;
  /** The loader for one server filter value ("" = none); `key` changes when it would load something else. */
  load: (filter: string) => { key: string; page: (cursor: string | undefined) => Promise<PageAnswer<T>> };
  serverFilter?: ServerFilter;
  /** A filter on the loaded rows: a select, shown when it has values. */
  choice?: { label: string; values: { key: string; label: string }[]; keep: (row: T, key: string) => boolean };
  exportAs?: { format: "xlsx" | "csv"; view: ExportView | null };
  /** The list behind a team KPI: the server filter value that shows it. */
  kpiList?: { filter: string; name: ListName };
  onOpen?: (row: T) => void;
  /** The order the list opens in, until a header is chosen; none: as loaded. */
  firstOrder?: (a: T, b: T) => number;
};

/** The message for a list that has nothing to show yet, or null when it has rows to draw. */
export function useStatusText(status: LoadStatus): string | null {
  const { t } = useTranslation();
  if (status === "noRun") return t("dashboards.screen.noRun");
  if (status === "noResults") return t("dashboards.screen.noResults");
  if (status === "loading") return t("common.loading");
  if (status === "error") return t("analysis.error");
  return null;
}

/** A whole list on screen: server filter, text filter, export, then the sortable table. */
export function ListView<T>({ me, runId, spec, first = "" }: {
  me: Me; runId: number; spec: ListSpec<T>;
  /** The server filter the list opens with. */
  first?: string;
}) {
  const { t } = useTranslation();
  const [server, setServer] = useState(first);
  const [text, setText] = useState("");
  const [chosen, setChosen] = useState("");
  const { key, page } = spec.load(server);
  const { rows, status } = useLoadAll(key, page);
  const message = useStatusText(status);
  const kept = chosen && spec.choice ? rows?.filter((r) => spec.choice!.keep(r, chosen)) : rows;
  const found = kept ? filterRows(kept, spec.columns, text) : [];
  const shown = spec.firstOrder ? [...found].sort(spec.firstOrder) : found;

  return (
    <section className="list">
      <div className="toolbar">
        {spec.serverFilter && (
          <label>
            {spec.serverFilter.label}{" "}
            <select value={server} onChange={(e) => setServer(e.target.value)}>
              <option value="">{t("analysis.all")}</option>
              {spec.serverFilter.values.map((v) => <option key={v} value={v}>{spec.serverFilter!.name(v)}</option>)}
            </select>
          </label>
        )}
        {spec.choice && spec.choice.values.length > 0 && (
          <label>
            {spec.choice.label}{" "}
            <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
              <option value="">{t("analysis.all")}</option>
              {spec.choice.values.map((v) => <option key={v.key} value={v.key}>{v.label}</option>)}
            </select>
          </label>
        )}
        <label>
          {t("analysis.filter")}{" "}
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        {spec.kpiList && spec.kpiList.filter === server && me.permissions.includes("lists:export")
          ? <ListDownload me={me} runId={runId} list={spec.kpiList.name} columns={spec.columns} rows={shown}
              ready={status === "ready" && rows !== null} narrowed={text.trim() !== "" || chosen !== ""} />
          : spec.exportAs && <ExportButton me={me} runId={runId} format={spec.exportAs.format} view={spec.exportAs.view} />}
      </div>
      {message ? <p className={status === "error" ? "error" : "muted"}>{message}</p>
        : shown.length === 0 ? <p className="muted">{t("analysis.empty")}</p>
        : <>
          {spec.onOpen && <p className="muted row-keys">{t("analysis.rowKeys")}</p>}
          <SortableTable columns={spec.columns} rows={shown} rowKey={spec.rowKey} caption={spec.caption} keyboard onOpen={spec.onOpen} />
        </>}
    </section>
  );
}
