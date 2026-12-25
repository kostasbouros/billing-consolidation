import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useRowKeys } from "../analysis/keys";
import { useStatusText } from "../analysis/ListView";
import { useSort } from "../analysis/sorting";
import type { components } from "../api/schema";
import { ListDownload } from "../analysis/ListDownload";
import { useCategories } from "../rules/categories";
import { DEVICE_LISTS, useRoute, type DeviceList } from "../route";
import { DeviceDrawer } from "./DeviceDrawer";
import { DeviceGrid, deviceColumns } from "./DeviceGrid";
import { FilterBar } from "./FilterBar";
import { MARK_MAX, MarkBar } from "./MarkBar";
import { useDevicePages } from "./pages";
import { splitFilters } from "./typed";

/** Every device of the month's run, filtered from the address. */
export function DevicesScreen({ me }: { me: components["schemas"]["Me"] }) {
  const { t, i18n } = useTranslation();
  const [route, go] = useRoute();
  const list = DEVICE_LISTS.includes(route.list as DeviceList) ? (route.list as DeviceList) : undefined;
  const filterKey = JSON.stringify(route.filters);
  const { api, keep } = useMemo(() => splitFilters(route.filters), [filterKey]);
  const [version, setVersion] = useState(0);
  const { rows: loaded, done, status, more } = useDevicePages(route.run, api, list, version);
  const works = me.permissions.includes("cases:work");
  const [picked, setPicked] = useState<ReadonlySet<string>>(new Set());
  const products = useMemo(() => [...new Set(loaded.flatMap((d) => d.mark?.product ?? []))], [loaded]);
  const own = useCategories();
  const columns = useMemo(() => deviceColumns(t, own), [t, own]);
  const found = useMemo(() => (keep ? loaded.filter(keep) : loaded), [loaded, keep]);
  const { shown: rows, sort, sortBy } = useSort(found, columns, done);
  // The device, not its place: a new order leaves the same one selected and its drawer open.
  const [chosen, setChosen] = useState<string | null>(null);
  const selected = useMemo(() => (chosen === null ? -1 : rows.findIndex((d) => d.device_key === chosen)), [rows, chosen]);
  const setSelected = (i: number) => setChosen(rows[i]?.device_key ?? null);
  const [open, setOpen] = useState(false);
  // Only devices on screen can be ticked: another list or month starts with none.
  useEffect(() => { setChosen(null); setOpen(false); setPicked(new Set()); }, [filterKey, route.run, list, version]);
  const toggle = (key: string) => setPicked((s) => {
    const next = new Set(s);
    if (!next.delete(key)) next.add(key);
    return next;
  });
  // While the drawer is open, j and k move it to the next or previous device.
  useRowKeys(rows.length, selected, setSelected, () => setOpen(true));
  const shown = open ? rows[selected] : undefined;
  // Keep asking for the next page until every device is in (the owner's choice: the whole run in one
  // list). A failed page stops this until Retry; new filters start a new load.
  useEffect(() => {
    if (status === "ready" && !done) more();
  }, [status, done, loaded.length, more]);
  const message = useStatusText(status);

  return (
    <section className="analysis">
      <h1>{t("frame.nav.devices")}</h1>
      {route.run === undefined ? <p className="muted">{t("dashboards.screen.noRun")}</p> : (
        <>
          {list && (
            <div className="toolbar kpi-list">
              <h2>{t(`analysis.list.names.${list}`)}</h2>
              <button type="button" className="secondary" onClick={() => go({ list: undefined })}>{t("analysis.list.all")}</button>
              <ListDownload me={me} runId={route.run} list={list} filters={route.filters} columns={columns} rows={rows}
                ready={done && status === "ready"} narrowed={Boolean(route.filters.mark || route.filters.device)} />
              {list === "resolved_unexplained" && <p className="muted">{t("analysis.list.resolvedNote")}</p>}
            </div>
          )}
          <FilterBar products={products} />
          {works && <MarkBar key={`${route.run}`} keys={[...picked]} onChanged={() => setVersion((n) => n + 1)} />}
          {message && loaded.length === 0 ? <p className={status === "error" ? "error" : "muted"}>{message}</p>

            : rows.length === 0 && done ? <p className="muted">{t("analysis.empty")}</p>
            : (
              <>
                <p className="muted" role="status">
                  {t(keep ? "analysis.devices.found" : "analysis.devices.loaded", { count: rows.length, n: rows.length.toLocaleString(i18n.language) })}
                  {!done && status === "ready" && ` · ${t("analysis.devices.more")}`}
                  {!done && sort && ` · ${t("analysis.devices.sortLater")}`}
                </p>
                {status === "error" && (
                  <p className="error">
                    {t("analysis.error")}{" "}
                    <button type="button" className="secondary" onClick={more}>{t("analysis.retry")}</button>
                  </p>
                )}
                {works && done && status === "ready" && rows.length > 0 && (
                  <p className="pick-all">
                    <button type="button" className="secondary" disabled={rows.length > MARK_MAX}
                      onClick={() => setPicked(new Set(rows.map((d) => d.device_key)))}>
                      {t("analysis.mark.all", { count: rows.length, n: rows.length.toLocaleString(i18n.language) })}
                    </button>{" "}
                    {picked.size > 0 && (
                      <button type="button" className="secondary" onClick={() => setPicked(new Set())}>{t("analysis.mark.clear")}</button>
                    )}
                    {rows.length > MARK_MAX && <span className="muted">{t("analysis.mark.tooMany", { n: MARK_MAX.toLocaleString(i18n.language) })}</span>}
                  </p>
                )}
                <p className="muted row-keys">{t("analysis.rowKeys")}</p>
                <DeviceGrid rows={rows} columns={columns} sorting={{ sort, sortBy }} selected={selected} focusSelected={!shown} onOpen={(i) => { setSelected(i); setOpen(true); }} onSelect={setSelected} onNearEnd={more}
                  picking={works ? { picked, toggle } : undefined} />
                {shown && <DeviceDrawer device={shown} onClose={() => setOpen(false)} />}
              </>
            )}
        </>
      )}
    </section>
  );
}
