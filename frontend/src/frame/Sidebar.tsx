import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { canAdminister } from "../admin/Administration";
import { api } from "../api/client";
import { useDashboardsChanged } from "../dashboards/events";
import { dashboardName } from "../dashboards/names";
import type { components } from "../api/schema";
import { buildRoute, useRoute, type Route, type Screen } from "../route";

type Me = components["schemas"]["Me"];
type Summary = components["schemas"]["DashboardSummary"];

const STORED = "portal.sidebar";
const GROUPS = ["own", "shared", "team", "default"] as const;

/** The analysis screens, each with the permission that opens it (phase-6 and phase-7 specs). */
const MAIN: { screen: Screen; permission: string }[] = [
  { screen: "dashboards", permission: "dashboards:read" },
  { screen: "reconciliation", permission: "runs:read" },
  { screen: "customers", permission: "runs:read" },
  { screen: "devices", permission: "runs:read" },
  { screen: "cases", permission: "cases:read" },
  { screen: "trends", permission: "runs:read" },
];

/** A narrow screen (styles.css has the same width): the menu starts closed and opens over the page. */
const NARROW = "(max-width: 56rem)";
const narrow = () => typeof window.matchMedia === "function" && window.matchMedia(NARROW).matches;

function storedOpen(): boolean {
  if (narrow()) return false;
  try {
    return localStorage.getItem(STORED) !== "closed";
  } catch {
    return true;
  }
}

/** A link to another screen keeps the month and the filters, so moving around stays in context. */
function link(route: Route, screen: Screen, rest = ""): string {
  return `#${buildRoute({ screen, rest, period: route.period, run: route.run, filters: route.filters })}`;
}

export function Sidebar({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [route] = useRoute();
  const [open, setOpen] = useState(storedOpen);
  const [dashboards, setDashboards] = useState<Summary[]>([]);
  const may = (permission: string) => me.permissions.includes(permission);
  const readsDashboards = may("dashboards:read");

  const readList = useCallback(() => {
    if (!readsDashboards) return;
    // A failed list leaves the rest of the menu working; the dashboards screen reports errors.
    api.GET("/api/v1/dashboards").then(({ data }) => data && setDashboards(data), () => undefined);
  }, [readsDashboards]);
  useEffect(readList, [readList]);
  useDashboardsChanged(readList);

  function toggle() {
    setOpen(!open);
    if (narrow()) return; // the stored choice is for a wide screen
    try {
      localStorage.setItem(STORED, open ? "closed" : "open");
    } catch {
      // storage blocked: the choice lasts for this page only
    }
  }

  // Opened over the page, the menu goes away once a screen is picked, on Esc or on a click outside.
  const closeOver = () => { if (narrow()) setOpen(false); };

  const item = (screen: Screen, label: string, current: boolean) => (
    <a href={link(route, screen)} aria-current={current ? "page" : undefined}>{label}</a>
  );

  return (
    <>
    {open && <div className="backdrop" onClick={closeOver} />}
    <aside className={open ? "sidebar" : "sidebar closed"}
      onKeyDown={(e) => { if (e.key === "Escape") closeOver(); }}
      onClick={(e) => { if ((e.target as HTMLElement).closest("a")) closeOver(); }}>
      <div className="sidebar-head">
        {open && <div className="brand">{t("frame.brand")}</div>}
        <button type="button" className="link toggle" aria-expanded={open} aria-controls="main-menu"
          aria-label={t(open ? "frame.collapse" : "frame.expand")} onClick={toggle}>
          {open ? "«" : "»"}
        </button>
      </div>
      <nav id="main-menu" aria-label={t("frame.main")} hidden={!open}>
        <ul>
          {MAIN.filter((m) => may(m.permission)).map((m) => (
            <li key={m.screen}>
              {/* On one dashboard, that dashboard's link is the current page, not the list's. */}
              {item(m.screen, t(`frame.nav.${m.screen}`),
                route.screen === m.screen && (m.screen !== "dashboards" || route.rest === ""))}
              {m.screen === "dashboards" && GROUPS.map((kind) => {
                const mine = dashboards.filter((d) => d.kind === kind);
                return mine.length > 0 && (
                  <ul key={kind} className="sub" aria-label={t(`frame.groups.${kind}`)}>
                    {mine.map((d) => (
                      <li key={d.id}>
                        <a href={link(route, "dashboards", `/${d.id}`)}
                          aria-current={route.screen === "dashboards" && route.rest === `/${d.id}` ? "page" : undefined}>
                          {dashboardName(t, d)}
                        </a>
                      </li>
                    ))}
                  </ul>
                );
              })}
            </li>
          ))}
        </ul>
        <hr />
        <ul>
          {may("imports:read") && <li>{item("imports", t("frame.nav.imports"), route.screen === "imports")}</li>}
          {(may("rules:read") || may("mappings:read")) && <li>{item("rules", t("frame.nav.rules"), route.screen === "rules")}</li>}
          {canAdminister(me) && <li>{item("admin", t("admin.title"), route.screen === "admin")}</li>}
        </ul>
      </nav>
    </aside>
    </>
  );
}
