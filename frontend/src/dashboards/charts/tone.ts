/** The plan 7.4 status colours (green, amber, crimson, slate), plus the accent for neutral data.
 * A colour is never the only signal: every use has a text label beside it. */
export type Tone = "ok" | "warn" | "bad" | "muted" | "info";

export const TONE_COLOUR: Record<Tone, string> = {
  ok: "var(--ok)",
  warn: "var(--warn)",
  bad: "var(--bad)",
  muted: "var(--muted)",
  info: "var(--accent)",
};
