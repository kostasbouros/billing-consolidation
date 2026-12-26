import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Administration } from "../admin/Administration";
import { api } from "../api/client";
import { CasesScreen } from "../cases/CasesScreen";
import type { components } from "../api/schema";
import { useRoute, type Screen } from "../route";
import { CustomersScreen } from "../customers/CustomersScreen";
import { DashboardScreen } from "../dashboards/DashboardScreen";
import { DevicesScreen } from "../devices/DevicesScreen";
import { DistributorsProvider } from "../imports/DistributorNames";
import { ImportsScreen } from "../imports/ImportsScreen";
import { ReconciliationScreen } from "../reconciliation/ReconciliationScreen";
import { CategoriesProvider } from "../rules/categories";
import { RulesScreen } from "../rules/RulesScreen";
import { TrendsScreen } from "../trends/TrendsScreen";
import { PeriodPicker } from "./PeriodPicker";
import { Placeholder } from "./Placeholder";
import { Sidebar } from "./Sidebar";
import { UserMenu } from "./UserMenu";

type Me = components["schemas"]["Me"];

/** The screens that show one month's results, and so carry the period picker. */
const BY_PERIOD: readonly string[] = ["dashboards", "reconciliation", "customers", "devices", "trends"] satisfies Screen[];

/** Everything around a screen once signed in: the menu, the period, the account. */
export function Frame({ me, onSignedOut }: { me: Me; onSignedOut: () => void }) {
  const [route, go] = useRoute();
  const readsRuns = me.permissions.includes("runs:read");
  const stale = route.period !== undefined || route.run !== undefined;

  useEffect(() => {
    // Without runs:read there is no month to show: drop one left by a link or a previous user.
    if (!readsRuns && stale) go({ period: undefined, run: undefined }, { replace: true });
  }, [readsRuns, stale, go]);

  async function signOut() {
    await api.POST("/api/v1/auth/logout");
    onSignedOut();
  }

  return (
    <div className="shell">
      <Sidebar me={me} />
      <div className="main">
        <header className="topbar">
          {BY_PERIOD.includes(route.screen) && readsRuns && <PeriodPicker me={me} />}
          <span className="spacer" />
          <ApiStatus />
          <UserMenu me={me} onSignOut={() => void signOut()} />
        </header>
        <main className="content"><CategoriesProvider on={readsRuns}><DistributorsProvider on={readsRuns}>
          {route.screen === "admin" ? <Administration me={me} path={route.rest} />
            : route.screen === "imports" ? <ImportsScreen me={me} />
            : route.screen === "dashboards" ? <DashboardScreen me={me} />
            : route.screen === "reconciliation" ? <ReconciliationScreen me={me} />
            : route.screen === "devices" ? <DevicesScreen me={me} />
            : route.screen === "customers" ? <CustomersScreen me={me} />
            : route.screen === "trends" ? <TrendsScreen />
            : route.screen === "cases" ? <CasesScreen me={me} />
            : route.screen === "rules" ? <RulesScreen me={me} />
            : <Placeholder screen={route.screen} />}
        </DistributorsProvider></CategoriesProvider></main>
      </div>
    </div>
  );
}

function ApiStatus() {
  const { t } = useTranslation();
  const [ready, setReady] = useState<boolean | null>(null);

  useEffect(() => {
    api.GET("/api/v1/health/ready").then(
      ({ response }) => setReady(response.ok),
      () => setReady(false),
    );
  }, []);

  // Only trouble is worth a place in the bar.
  return ready === false ? <span role="alert" className="status bad">{t("frame.api.notReady")}</span> : null;
}
