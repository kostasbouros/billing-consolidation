import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { useRoute } from "../route";
import { loadDashboard, useWidgetData, type Loaded } from "./api";
import { DashboardGrid } from "./DashboardGrid";
import { WidgetView } from "./widgets/WidgetView";

type Me = components["schemas"]["Me"];

/** "#/dashboards/7" names a dashboard; "#/dashboards" is the user's default (their own copy of
 * it if they saved one). */
function idIn(rest: string): number | null | "bad" {
  if (rest === "") return null;
  const m = /^\/([1-9]\d*)$/.exec(rest);
  return m ? Number(m[1]) : "bad";
}

export function DashboardScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [route] = useRoute();
  const may = (p: string) => me.permissions.includes(p);
  const named = idIn(route.rest);
  const [defaultId, setDefaultId] = useState<number | "none" | "unreachable" | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const id = named === null ? (typeof defaultId === "number" ? defaultId : null) : named;

  useEffect(() => {
    if (named !== null || !may("dashboards:read")) return;
    let live = true;
    api.GET("/api/v1/dashboards").then(
      ({ data }) => live && setDefaultId(data ? (data.find((d) => d.kind === "default")?.id ?? "none") : "unreachable"),
      () => live && setDefaultId("unreachable"),
    );
    return () => {
      live = false;
    };
    // The permission list does not change while signed in, so only the address is watched.
  }, [named]);

  useEffect(() => {
    if (typeof id !== "number") return;
    let live = true;
    setLoaded(null);
    void loadDashboard(id).then((answer) => live && setLoaded(answer));
    return () => {
      live = false;
    };
  }, [id]);

  const widgets = loaded?.ok ? loaded.dashboard.layout.widgets : [];
  const data = useWidgetData(route.run, widgets);

  if (!may("dashboards:read")) {
    return <section><h1>{t("admin.noAccess")}</h1><p>{t("admin.noAccessWhy")}</p></section>;
  }
  if (named === "bad" || defaultId === "none" || (loaded && !loaded.ok && loaded.status === 404)) {
    return <section><h1>{t("dashboards.screen.notFound")}</h1></section>;
  }
  if (defaultId === "unreachable" || (loaded && !loaded.ok)) {
    return <section><p className="error">{loaded && !loaded.ok && loaded.message ? loaded.message : t("common.unreachable")}</p></section>;
  }
  if (!loaded) return <p className="muted">{t("common.loading")}</p>;

  return (
    <section className="dashboard">
      <h1>{loaded.dashboard.name}</h1>
      {data.error && <p className={data.error === "unreachable" ? "error" : "muted"}>{t(`dashboards.screen.${data.error}`)}</p>}
      <DashboardGrid widgets={widgets} editing={false}
        render={(w) => <WidgetView widget={w} result={data.results?.[w.id]} period={route.period} run={route.run} />} />
    </section>
  );
}
