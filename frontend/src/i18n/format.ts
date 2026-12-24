// Dates dd/MM/yyyy, times in Europe/Athens, numbers in el-GR (plan 7.4), through Intl only.
import type { Language } from "./index";

const ZONE = "Europe/Athens";

function parts(d: Date | string, timeZone: string): Record<string, string> {
  const out: Record<string, string> = {};
  const format = new Intl.DateTimeFormat("en-GB", {
    timeZone,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  for (const p of format.formatToParts(new Date(d))) out[p.type] = p.value;
  return out;
}

export function formatDate(d: Date | string): string {
  const p = parts(d, ZONE);
  return `${p.day}/${p.month}/${p.year}`;
}

export function formatDateTime(d: Date | string): string {
  const p = parts(d, ZONE);
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`;
}

/** The audit log keeps UTC times (decided 2026-12-22). */
export function formatUtc(d: Date | string): string {
  const p = parts(d, "UTC");
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute} UTC`;
}

export function formatNumber(n: number, digits = 0): string {
  return new Intl.NumberFormat("el-GR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

/** "2026-11" as "11/26", for the narrow labels under a chart. */
export function shortPeriod(period: string): string {
  return `${period.slice(5, 7)}/${period.slice(2, 4)}`;
}

const LOCALES: Record<Language, string> = { el: "el-GR", en: "en-GB" };

/** "2026-11" as "Νοέμβριος 2026" or "November 2026". */
export function formatPeriod(period: string, lang: Language): string {
  const [year = NaN, month = NaN] = period.split("-").map(Number);
  const first = new Date(Date.UTC(year, month - 1, 1));
  // Month and year together give the nominative in Greek ("Νοέμβριος"); the month alone gives
  // the genitive ("Νοεμβρίου").
  const text = new Intl.DateTimeFormat(LOCALES[lang] ?? lang, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(first);
  return text.charAt(0).toLocaleUpperCase(lang) + text.slice(1);
}
