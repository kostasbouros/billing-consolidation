import { useMemo } from "react";
import { useDistributorNames } from "../imports/DistributorNames";
import { useCategories } from "../rules/categories";

/** The dimensions whose values people keep in a list of the portal. They are few and known here, so
 * they are picked from that list, and a dimension without any is not offered. */
export const LISTED = ["category", "distributor"] as const;
export type ListedKey = (typeof LISTED)[number];
export const isListed = (d: string): d is ListedKey => (LISTED as readonly string[]).includes(d);

export function useListed() {
  const category = useCategories();
  const distributor = useDistributorNames();
  return useMemo(() => ({ category, distributor }), [category, distributor]);
}
export type Listed = ReturnType<typeof useListed>;
