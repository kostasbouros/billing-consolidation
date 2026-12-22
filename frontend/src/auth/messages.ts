// Wording shared by the sign-in screens.

/** "Try again in N minutes." from a 429's Retry-After (seconds), rounded up. */
export function tooManyAttempts(response: Response): string {
  const seconds = Number(response.headers.get("Retry-After"));
  if (!Number.isFinite(seconds) || seconds <= 0) return "Too many attempts. Try again later.";
  const minutes = Math.ceil(seconds / 60);
  return `Too many attempts. Try again in ${minutes} minute${minutes === 1 ? "" : "s"}.`;
}

export const UNREACHABLE = "Cannot reach the API, try again";
