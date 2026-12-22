// Wording shared by the sign-in screens.
import type { TFunction } from "i18next";

/** "Try again in N minutes." from a 429's Retry-After (seconds), rounded up. */
export function tooManyAttempts(response: Response, t: TFunction): string {
  const seconds = Number(response.headers.get("Retry-After"));
  if (!Number.isFinite(seconds) || seconds <= 0) return t("auth.tooManyLater");
  return t("auth.tooManyMinutes", { count: Math.ceil(seconds / 60) });
}
