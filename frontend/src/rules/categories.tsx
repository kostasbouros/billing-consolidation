import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Known = components["schemas"]["KnownCategoryOut"];

const Categories = createContext<{ known: Known[]; reload: () => void }>({ known: [], reload: () => undefined });

/** The categories users made, read once for every screen; `on` for those who may read runs. */
export function CategoriesProvider({ on, children }: { on: boolean; children: ReactNode }) {
  const [known, setKnown] = useState<Known[]>([]);
  const reload = useCallback(() => {
    if (!on) return;
    // Without the names a device's category reads "Own category"; nothing else depends on them.
    api.GET("/api/v1/rule-categories").then(({ data }) => setKnown(Array.isArray(data) ? data : []), () => undefined);
  }, [on]);
  useEffect(reload, [reload]);
  const value = useMemo(() => ({ known, reload }), [known, reload]);
  return <Categories.Provider value={value}>{children}</Categories.Provider>;
}

/** Their names in the interface's language: Greek in Greek, English in any other. */
export function useCategories() {
  const { t, i18n } = useTranslation();
  const { known, reload } = useContext(Categories);
  const greek = i18n.language === "el";
  return useMemo(() => {
    const names = new Map(known.map((c) => [c.key, greek ? c.name_el : c.name_en]));
    return { known, reload, name: (key: string) => names.get(key) ?? t("dashboards.outcome.own_category") };
  }, [known, reload, greek, t]);
}

export type CategoryNames = ReturnType<typeof useCategories>;
