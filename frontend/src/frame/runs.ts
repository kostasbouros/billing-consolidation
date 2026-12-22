import type { components } from "../api/schema";

type RunOut = components["schemas"]["RunOut"];

/** One month in the period picker and the run whose results it shows. */
export type PeriodChoice = { period: string; runId: number; published: boolean };

/** One choice per month, newest month first: its published run, else (for someone who may see
 * unpublished runs) its newest succeeded run. A replaced run goes back to "succeeded" but keeps
 * its published_at, so the status, not the date, says which run is published. */
export function choices(runs: RunOut[], canSeeUnpublished: boolean): PeriodChoice[] {
  const byMonth = new Map<string, PeriodChoice>();
  for (const r of [...runs].sort((a, b) => b.id - a.id)) {
    const published = r.status === "published";
    if (!published && !(canSeeUnpublished && r.status === "succeeded")) continue;
    const held = byMonth.get(r.period);
    if (!held || (published && !held.published)) byMonth.set(r.period, { period: r.period, runId: r.id, published });
  }
  return [...byMonth.values()].sort((a, b) => b.period.localeCompare(a.period));
}

/** The newest published month, else the newest month. */
export function defaultChoice(c: PeriodChoice[]): PeriodChoice | undefined {
  return c.find((x) => x.published) ?? c[0];
}
