import { useTranslation } from "react-i18next";
import type { components } from "../api/schema";
import { useRoute } from "../route";
import { MappingsPage } from "./MappingsPage";
import { RulesPage } from "./RulesPage";

type Me = components["schemas"]["Me"];

/** Rules & mappings (plan 7.3): "#/rules" is the rule editor, "#/rules/mappings" the queue. */
export function RulesScreen({ me }: { me: Me }) {
  const { t } = useTranslation();
  const [route] = useRoute();
  const may = (p: string) => me.permissions.includes(p);
  const pages = [
    ...(may("rules:read") ? [{ rest: "", label: t("rules.title") }] : []),
    ...(may("mappings:read") ? [{ rest: "/mappings", label: t("mappings.title") }] : []),
  ];
  const page = pages.find((p) => p.rest === route.rest) ?? pages[0];

  return (
    <section className="analysis">
      <h1>{t("frame.nav.rules")}</h1>
      <nav aria-label={t("frame.nav.rules")} className="tabs">
        {pages.map((p) => (
          <a key={p.rest} href={`#/rules${p.rest}`} aria-current={p === page ? "page" : undefined}>{p.label}</a>
        ))}
      </nav>
      {page?.rest === "" && <RulesPage me={me} />}
      {page?.rest === "/mappings" && <MappingsPage me={me} />}
    </section>
  );
}
