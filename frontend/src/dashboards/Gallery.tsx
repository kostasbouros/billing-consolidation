import { useTranslation } from "react-i18next";
import { Drawer } from "../analysis/Drawer";
import type { Widget, WidgetType } from "./api";
import { START } from "./layout";
import { OWN, READY } from "./ready";
import type { Registry } from "./registry";
import { widgetName } from "./widgets/common";

export type Start = Pick<Widget, "type" | "version" | "config" | "w" | "h">;

/** What can be added: a widget built from nothing, the ready-made ones, and the older types. */
export function Gallery({ registry, catalogue, onAdd, onClose }: {
  registry: Registry; catalogue: WidgetType[]; onAdd: (start: Start) => void; onClose: () => void;
}) {
  const { t } = useTranslation();
  const offered = new Set(registry.measures.filter((m) => m.status === "active").map((m) => m.key));
  const measure = (r: typeof OWN): Start => ({ type: "measure", version: 1, ...r });
  return (
    <Drawer title={t("dashboards.gallery.add")} onClose={onClose} side>
      <div className="gallery">
        <button type="button" onClick={() => onAdd(measure(OWN))}>{t("dashboards.gallery.own")}</button>
        <h3 id="gallery-ready">{t("dashboards.gallery.ready")}</h3>
        <ul aria-labelledby="gallery-ready">
          {READY.filter((r) => offered.has(String(r.config.measure))).map((r) => (
            <li key={JSON.stringify(r.config)}>
              <button type="button" className="secondary" onClick={() => onAdd(measure(r))}>
                {widgetName(t, { ...measure(r), id: "", x: 0, y: 0 })}
              </button>
            </li>
          ))}
        </ul>
        <h3 id="gallery-others">{t("dashboards.gallery.others")}</h3>
        <ul aria-labelledby="gallery-others">
          {catalogue.map((c) => (
            <li key={c.name}>
              <button type="button" className="secondary"
                onClick={() => onAdd({ type: c.name, version: c.version, ...(START[c.name] ?? { w: 6, h: 4, config: {} }) })}>
                {t(`dashboards.widget.${c.name}`)}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </Drawer>
  );
}
