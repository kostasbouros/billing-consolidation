import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { FollowBatch } from "./BatchStage";
import { Dropzone } from "./Dropzone";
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
      {month && me.permissions.includes("imports:create") && (
        <Dropzone key={month.period} period={month.period} locked={month.status === "locked"}
          onUploaded={() => undefined} sent={(id) => <FollowBatch id={id} />} />
      )}
    </>
  );
}
