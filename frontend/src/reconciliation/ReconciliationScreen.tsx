import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { ListView } from "../analysis/ListView";
import { buildRoute, useRoute } from "../route";
import { useCategories } from "../rules/categories";
import { SummaryPanel } from "./SummaryPanel";
import { TAB_IDS, tabSpec, type TabId } from "./tabs";

type Me = components["schemas"]["Me"];

/** The filter a KPI card's list opens its tab with. */
const FIRST: Record<string, string> = { "overdue|overdue_lines": "overdue", "active-units|active_not_billed": "not_invoiced_anywhere" };

/** The month's reconciliation lists, one tab each; the tab is in the address. */
export function ReconciliationScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const own = useCategories();
  const [route] = useRoute();
  const asked = route.rest.replace(/^\//, "");
  const tab: TabId = (TAB_IDS as readonly string[]).includes(asked) ? (asked as TabId) : "products";

  return (
    <section className="analysis">
      <h1>{t("frame.nav.reconciliation")}</h1>
      {route.period !== undefined && <SummaryPanel key={route.period} me={me} period={route.period} />}
      <nav className="tabs" aria-label={t("frame.nav.reconciliation")}>
        {TAB_IDS.map((id) => (
          <a key={id} href={`#${buildRoute({ screen: "reconciliation", rest: `/${id}`, period: route.period, run: route.run })}`}
            aria-current={id === tab ? "page" : undefined}>{t(`analysis.tabs.${id}`)}</a>
        ))}
      </nav>
      {route.run === undefined ? <p className="muted">{t("dashboards.screen.noRun")}</p>
        : <ListView key={`${route.run}|${tab}|${route.list ?? ""}`} me={me}
            first={FIRST[`${tab}|${route.list}`]} runId={route.run} spec={tabSpec(tab, t, route.run, own)} />}
    </section>
  );
}
