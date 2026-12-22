import { useTranslation } from "react-i18next";
import type { Route } from "../route";

/** A screen that arrives in a later slice of Phase 6, or an address that names no screen. */
export function Placeholder({ screen }: { screen: Route["screen"] }) {
  const { t } = useTranslation();
  if (screen === "unknown") {
    return (
      <>
        <h1>{t("frame.notFound")}</h1>
        <p className="muted">{t("frame.notFoundWhy")}</p>
      </>
    );
  }
  return (
    <>
      <h1>{t(`frame.nav.${screen}`)}</h1>
      <p className="muted">{t("frame.laterSlice")}</p>
    </>
  );
}
