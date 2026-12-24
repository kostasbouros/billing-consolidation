/** A month's matched devices as the dashboard card counts them: by ID or by vehicle, on the 3DT
 * invoice. period_kpi keeps the two apart, and its "matched" is by ID only. A month without one of
 * them (old history) has no answer, rather than a lower one. */
export function matchedOf(p: { matched: number | null; name_matched?: number | null }): number | null {
  return typeof p.matched === "number" && typeof p.name_matched === "number" ? p.matched + p.name_matched : null;
}
