import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Drawer } from "../analysis/Drawer";
import type { Widget, WidgetType } from "./api";
import { AskAi } from "./AskAi";
import { START } from "./layout";
import { OWN, READY } from "./ready";
import type { Registry } from "./registry";
import { widgetName } from "./widgets/common";

export type Start = Pick<Widget, "type" | "version" | "config" | "w" | "h">;

/** What can be added: a widget built from nothing, those the AI proposes, the ready-made ones, and the older types. */
export function Gallery({ registry, catalogue, run, onAdd, onAddAll, onClose }: {
  registry: Registry; catalogue: WidgetType[]; run?: number;
  onAdd: (start: Start) => void; onAddAll: (starts: Start[]) => void; onClose: () => void;
}) {
  const { t } = useTranslation();
  const [asking, setAsking] = useState(false);
  const offered = new Set(registry.measures.filter((m) => m.status === "active").map((m) => m.key));
  const measure = (r: typeof OWN): Start => ({ type: "measure", version: 1, ...r });
  if (asking && run !== undefined) {
    return (
      <Drawer title={t("dashboards.ask.title")} onClose={onClose} side>
        <AskAi registry={registry} run={run} onAdd={onAddAll} />
      </Drawer>
    );
  }
  return (
    <Drawer title={t("dashboards.gallery.add")} onClose={onClose} side>
      <div className="gallery">
        <button type="button" onClick={() => onAdd(measure(OWN))}>{t("dashboards.gallery.own")}</button>
        {registry.ai && run !== undefined && (
          <button type="button" className="secondary" onClick={() => setAsking(true)}>{t("dashboards.ask.title")}</button>
        )}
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
