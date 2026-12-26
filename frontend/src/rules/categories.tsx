import { createContext, useContext, useMemo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useKnown, type Known } from "../api/known";
import type { components } from "../api/schema";

type KnownCategory = components["schemas"]["KnownCategoryOut"];

const Categories = createContext<Known<KnownCategory>>({ known: [], reload: () => undefined });
const read = () => api.GET("/api/v1/rule-categories");

/** The categories users made, read once for every screen; `on` for those who may read runs. Without
 * the names a device's category reads "Own category"; nothing else depends on them. */
export function CategoriesProvider({ on, children }: { on: boolean; children: ReactNode }) {
  return <Categories.Provider value={useKnown(on, read)}>{children}</Categories.Provider>;
}

/** Their names in the interface's language: Greek in Greek, English in any other. */
export function useCategories() {
  const { t, i18n } = useTranslation();
  const { known, reload } = useContext(Categories);
  const greek = i18n.language === "el";
  return useMemo(() => {
    const names = new Map(known.map((c) => [c.key, greek ? c.name_el : c.name_en]));
    const name = (key: string) => names.get(key) ?? t("dashboards.outcome.own_category");
    /** With "(deleted)" where it is, for lists and widgets: a new category may have its name. */
    const deleted = new Set(known.filter((c) => !c.in_use).map((c) => c.key));
    const label = (key: string) => (deleted.has(key) ? t("analysis.devices.deletedCategory", { name: name(key) }) : name(key));
    /** What a list offers: those of today first, then the deleted ones, which a past month may
     * still show. `picked` stays offered while the names load, or when the server lacks it. */
    const choices = (picked: string | null) => {
      const keys = [...known.filter((c) => c.in_use), ...known.filter((c) => !c.in_use)].map((c) => c.key);
      return [...new Set([...keys, ...(picked ? [picked] : [])])].map((key) => ({ key, label: label(key) }));
    };
    return { known, reload, name, label, choices };
  }, [known, reload, greek, t]);
}

export type CategoryNames = ReturnType<typeof useCategories>;
