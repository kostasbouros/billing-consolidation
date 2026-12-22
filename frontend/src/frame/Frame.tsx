import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Administration } from "../admin/Administration";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { useRoute, type Screen } from "../route";
import { PeriodPicker } from "./PeriodPicker";
import { Placeholder } from "./Placeholder";
import { Sidebar } from "./Sidebar";
import { UserMenu } from "./UserMenu";

type Me = components["schemas"]["Me"];

/** The screens that show one month's results, and so carry the period picker. */
const BY_PERIOD: readonly string[] = ["dashboards", "reconciliation", "customers", "devices", "trends"] satisfies Screen[];

/** Everything around a screen once signed in: the menu, the period, the account. */
export function Frame({ me, onSignedOut }: { me: Me; onSignedOut: () => void }) {
  const [route] = useRoute();

  async function signOut() {
    await api.POST("/api/v1/auth/logout");
    onSignedOut();
  }

  return (
    <div className="shell">
      <Sidebar me={me} />
      <div className="main">
        <header className="topbar">
          {BY_PERIOD.includes(route.screen) && me.permissions.includes("runs:read") && <PeriodPicker me={me} />}
          <span className="spacer" />
          <ApiStatus />
          <UserMenu me={me} onSignOut={() => void signOut()} />
        </header>
        <main className="content">
          {route.screen === "admin" ? <Administration me={me} path={route.rest} /> : <Placeholder screen={route.screen} />}
        </main>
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

  if (ready === null) return <span className="status">{t("frame.api.checking")}</span>;
  return (
    <span className={`status ${ready ? "ok" : "bad"}`}>{t(ready ? "frame.api.ready" : "frame.api.notReady")}</span>
  );
}
