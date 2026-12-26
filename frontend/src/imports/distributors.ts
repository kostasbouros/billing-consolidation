import type { TFunction } from "i18next";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { components } from "../api/schema";

export type Distributor = components["schemas"]["DistributorOut"];

/** The list of 3DTracking distributors, the removed ones too: files may still have them. */
export function useDistributors(): Distributor[] | "failed" | null {
  const [list, setList] = useState<Distributor[] | "failed" | null>(null);
  useEffect(() => {
    let live = true;
    api.GET("/api/v1/distributors").then(
      ({ data }) => live && setList(data ?? "failed"),
      () => live && setList("failed"),
    );
    return () => {
      live = false;
    };
  }, []);
  return list;
}

/** The regions in use, each once, for a box that suggests them. */
export function regionsOf(list: Distributor[]): string[] {
  return [...new Set(list.flatMap((d) => (d.region ? [d.region] : [])))].sort((a, b) => a.localeCompare(b));
}

export function distributorName(d: Distributor, t: TFunction): string {
  return d.removed ? t("admin.distributors.removed", { name: d.name }) : d.name;
}
