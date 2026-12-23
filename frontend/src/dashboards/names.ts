/** A ready-made team dashboard is named in the reader's language; any other as its owner wrote it. */
export function dashboardName(t: (key: string) => string, d: { name: string; team?: string | null }): string {
  return d.team ? t(`dashboards.team.${d.team}`) : d.name;
}
