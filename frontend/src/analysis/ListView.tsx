import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { ExportButton, type ExportView } from "./ExportButton";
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
  exportAs?: { format: "xlsx" | "csv"; view: ExportView | null };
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
export function ListView<T>({ me, runId, spec }: { me: Me; runId: number; spec: ListSpec<T> }) {
  const { t } = useTranslation();
  const [server, setServer] = useState("");
  const [text, setText] = useState("");
  const { key, page } = spec.load(server);
  const { rows, status } = useLoadAll(key, page);
  const message = useStatusText(status);
  const found = rows ? filterRows(rows, spec.columns, text) : [];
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
        <label>
          {t("analysis.filter")}{" "}
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        {spec.exportAs && <ExportButton me={me} runId={runId} format={spec.exportAs.format} view={spec.exportAs.view} />}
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
