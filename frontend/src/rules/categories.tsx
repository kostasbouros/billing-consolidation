import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { components } from "../api/schema";

type Known = components["schemas"]["KnownCategoryOut"];

/** Waits before asking again for names that did not load. */
const RETRY_MS = [2_000, 4_000, 8_000, 16_000, 32_000];

const Categories = createContext<{ known: Known[]; reload: () => void }>({ known: [], reload: () => undefined });

/** The categories users made, read once for every screen; `on` for those who may read runs. */
export function CategoriesProvider({ on, children }: { on: boolean; children: ReactNode }) {
  const [known, setKnown] = useState<Known[]>([]);
  const asking = useRef<{ live: boolean; wait?: ReturnType<typeof setTimeout> }>({ live: false });
  const stop = useCallback(() => {
    asking.current.live = false;
    clearTimeout(asking.current.wait);
  }, []);
  const reload = useCallback(() => {
    stop();
    if (!on) return;
    const mine: typeof asking.current = { live: true };
    asking.current = mine;
    // Without the names a device's category reads "Own category"; nothing else depends on them.
    // A failure keeps the names there are, and one that may pass is tried again.
    const ask = (tries: number) => {
      const failed = () => {
        if (mine.live && tries < RETRY_MS.length) mine.wait = setTimeout(() => ask(tries + 1), RETRY_MS[tries]);
      };
      api.GET("/api/v1/rule-categories").then(({ data, response }) => {
        if (!mine.live) return;
        if (Array.isArray(data)) setKnown(data);
        else if (response.status >= 500) failed();
      }, failed);
    };
    ask(0);
  }, [on, stop]);
  useEffect(() => { reload(); return stop; }, [reload, stop]);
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
