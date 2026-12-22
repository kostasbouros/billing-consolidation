/** The server's own reason (a problem+json title) when there is one, else the fallback. */
export function problemTitle(problem: unknown, fallback: string): string {
  if (problem && typeof problem === "object" && "title" in problem) {
    const title = (problem as { title: unknown }).title;
    if (typeof title === "string" && title) return title;
  }
  return fallback;
}
