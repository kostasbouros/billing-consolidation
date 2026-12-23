import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useRowKeys } from "../analysis/keys";
import { useStatusText } from "../analysis/ListView";
import type { components } from "../api/schema";
import { ListDownload } from "../analysis/ListDownload";
import { DEVICE_LISTS, useRoute, type DeviceList } from "../route";
import { DeviceDrawer } from "./DeviceDrawer";
import { DeviceGrid, deviceColumns } from "./DeviceGrid";
import { FilterBar } from "./FilterBar";
import { useDevicePages } from "./pages";
import { splitFilters } from "./typed";

/** Every device of the month's run, filtered from the address. */
export function DevicesScreen({ me }: { me: components["schemas"]["Me"] }) {
  const { t, i18n } = useTranslation();
  const [route, go] = useRoute();
  const list = DEVICE_LISTS.includes(route.list as DeviceList) ? (route.list as DeviceList) : undefined;
  const filterKey = JSON.stringify(route.filters);
  const { api, keep } = useMemo(() => splitFilters(route.filters), [filterKey]);
  const { rows: loaded, done, status, more } = useDevicePages(route.run, api, list);
  const rows = useMemo(() => (keep ? loaded.filter(keep) : loaded), [loaded, keep]);
  const [selected, setSelected] = useState(-1);
  const [open, setOpen] = useState(false);
  useEffect(() => { setSelected(-1); setOpen(false); }, [filterKey, route.run, list]);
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
              <ListDownload me={me} runId={route.run} list={list} filters={route.filters} columns={deviceColumns(t)} rows={rows}
                ready={done && status === "ready"} />
              {list === "resolved_unexplained" && <p className="muted">{t("analysis.list.resolvedNote")}</p>}
            </div>
          )}
          <FilterBar />
          {message && loaded.length === 0 ? <p className={status === "error" ? "error" : "muted"}>{message}</p>

            : rows.length === 0 && done ? <p className="muted">{t("analysis.empty")}</p>
            : (
              <>
                <p className="muted" role="status">
                  {t(keep ? "analysis.devices.found" : "analysis.devices.loaded", { count: rows.length, n: rows.length.toLocaleString(i18n.language) })}
                  {!done && status === "ready" && ` · ${t("analysis.devices.more")}`}
                </p>
                {status === "error" && (
                  <p className="error">
                    {t("analysis.error")}{" "}
                    <button type="button" className="secondary" onClick={more}>{t("analysis.retry")}</button>
                  </p>
                )}
                <p className="muted row-keys">{t("analysis.rowKeys")}</p>
                <DeviceGrid rows={rows} selected={selected} focusSelected={!shown} onOpen={(i) => { setSelected(i); setOpen(true); }} onSelect={setSelected} onNearEnd={more} />
                {shown && <DeviceDrawer device={shown} onClose={() => setOpen(false)} />}
              </>
            )}
        </>
      )}
    </section>
  );
}
