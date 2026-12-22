import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useRowKeys } from "../analysis/keys";
import { useStatusText } from "../analysis/ListView";
import { useRoute } from "../route";
import { DeviceGrid } from "./DeviceGrid";
import { FilterBar } from "./FilterBar";
import { useDevicePages, type Device } from "./pages";

/** Every device of the month's run, filtered from the address. */
export function DevicesScreen() {
  const { t, i18n } = useTranslation();
  const [route] = useRoute();
  const { rows, done, status, more } = useDevicePages(route.run, route.filters);
  const [selected, setSelected] = useState(-1);
  const [, setOpened] = useState<Device | null>(null);
  const filterKey = JSON.stringify(route.filters);
  useEffect(() => setSelected(-1), [filterKey, route.run]);
  useRowKeys(rows.length, selected, setSelected, (i) => setOpened(rows[i] ?? null));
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
                  {!done && ` · ${t("analysis.devices.more")}`}
                </p>
                <DeviceGrid rows={rows} selected={selected} onOpen={(i) => { setSelected(i); setOpened(rows[i] ?? null); }} onNearEnd={more} />
              </>
            )}
        </>
      )}
    </section>
  );
}
