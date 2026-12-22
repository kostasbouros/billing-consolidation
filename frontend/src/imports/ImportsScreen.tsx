import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { MonthBar, type Month } from "./MonthBar";

type Me = components["schemas"]["Me"];

/** Plan 7.3: a month's files, from upload to a published run. */
export function ImportsScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [month, setMonth] = useState<Month | null>(null);

  if (!me.permissions.includes("imports:read")) {
    return (
      <>
        <h1>{t("admin.noAccess")}</h1>
        <p className="muted">{t("admin.noAccessWhy")}</p>
      </>
    );
  }
  return (
    <>
      <h1>{t("imports.title")}</h1>
      <MonthBar me={me} onMonth={setMonth} />
      {month && <div className="imports-month" data-period={month.period} />}
    </>
  );
}
