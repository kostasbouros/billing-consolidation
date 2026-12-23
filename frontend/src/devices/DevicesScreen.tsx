import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useRowKeys } from "../analysis/keys";
import { useStatusText } from "../analysis/ListView";
import { useRoute } from "../route";
import { DeviceDrawer } from "./DeviceDrawer";
import { DeviceGrid } from "./DeviceGrid";
import { FilterBar } from "./FilterBar";
import { useDevicePages } from "./pages";

/** Every device of the month's run, filtered from the address. */
export function DevicesScreen() {
  const { t, i18n } = useTranslation();
  const [route] = useRoute();
  const { rows, done, status, more } = useDevicePages(route.run, route.filters);
  const [selected, setSelected] = useState(-1);
  const [open, setOpen] = useState(false);
  const filterKey = JSON.stringify(route.filters);
  useEffect(() => { setSelected(-1); setOpen(false); }, [filterKey, route.run]);
  // While the drawer is open, j and k move it to the next or previous device.
  useRowKeys(rows.length, selected, setSelected, () => setOpen(true));
  const shown = open ? rows[selected] : undefined;
  // Keep asking for the next page until every device is in (the owner's choice: the whole run in one
  // list). A failed page stops this until Retry; new filters start a new load.
  useEffect(() => {
    if (status === "ready" && !done) more();
  }, [status, done, rows.length, more]);
  const message = useStatusText(status);

  return (
    <section className="analysis">
      <h1>{t("frame.nav.devices")}</h1>
      {route.run === undefined ? <p className="muted">{t("dashboards.screen.noRun")}</p> : (
        <>
          <FilterBar />
          {message && rows.length === 0 ? <p className={status === "error" ? "error" : "muted"}>{message}</p>
            : rows.length === 0 ? <p className="muted">{t("analysis.empty")}</p>
            : (
              <>
                <p className="muted" role="status">
                  {t("analysis.devices.loaded", { count: rows.length, n: rows.length.toLocaleString(i18n.language) })}
                  {!done && status === "ready" && ` · ${t("analysis.devices.more")}`}
                </p>
                {status === "error" && (
                  <p className="error">
                    {t("analysis.error")}{" "}
                    <button type="button" className="secondary" onClick={more}>{t("analysis.retry")}</button>
                  </p>
                )}
                <DeviceGrid rows={rows} selected={selected} focusSelected={!shown} onOpen={(i) => { setSelected(i); setOpen(true); }} onSelect={setSelected} onNearEnd={more} />
                {shown && <DeviceDrawer device={shown} onClose={() => setOpen(false)} />}
              </>
            )}
        </>
      )}
    </section>
  );
}
