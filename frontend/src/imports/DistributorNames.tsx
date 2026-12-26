import { createContext, useContext, useMemo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useKnown, type Known } from "../api/known";
import { distributorName, type Distributor } from "./distributors";

const Distributors = createContext<Known<Distributor>>({ known: [], reload: () => undefined });
const read = () => api.GET("/api/v1/distributors");

/** The 3DTracking distributors (ADR 0017), read once for every screen that names one. */
export function DistributorsProvider({ on, children }: { on: boolean; children: ReactNode }) {
  return <Distributors.Provider value={useKnown(on, read)}>{children}</Distributors.Provider>;
}

/** Their names by id. In an address and a widget's settings the id is text. */
export function useDistributorNames() {
  const { t } = useTranslation();
  const { known, reload } = useContext(Distributors);
  return useMemo(() => {
    const names = new Map(known.map((d) => [String(d.id), distributorName(d, t)]));
    /** `label`: the server's own name, for while the list loads. */
    const label = (id: string | number, label?: string | null) => names.get(String(id)) ?? label ?? t("dashboards.dimension.distributor");
    /** A device's: "No distributor" without one. */
    const name = (id: number | null | undefined) => (id == null ? t("imports.distributor.none") : label(id));
    /** What a list offers: the removed ones last, as a past month may still show them. */
    const choices = (picked: string | null) => {
      const ids = [...known.filter((d) => !d.removed), ...known.filter((d) => d.removed)].map((d) => String(d.id));
      return [...new Set([...ids, ...(picked ? [picked] : [])])].map((key) => ({ key, label: label(key) }));
    };
    return { known, reload, name, label, choices };
  }, [known, reload, t]);
}
