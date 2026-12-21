// The only way the front end calls the API (CLAUDE.md). Types come from `npm run gen:api`.
import createClient from "openapi-fetch";
import type { paths } from "./schema";

export const api = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? "",
  credentials: "same-origin",
  // Look fetch up per call, so a replaced global (tests, polyfills) is used.
  fetch: (request: Request) => globalThis.fetch(request),
});

// Writes carry the CSRF token the server set in a readable cookie (phase-5 spec).
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

function csrfToken(): string | undefined {
  const match = /(?:^|;\s*)portal_csrf=([^;]*)/.exec(globalThis.document?.cookie ?? "");
  return match?.[1] === undefined ? undefined : decodeURIComponent(match[1]);
}

api.use({
  onRequest({ request }) {
    const token = csrfToken();
    if (token && !SAFE_METHODS.has(request.method)) request.headers.set("X-CSRF-Token", token);
    return request;
  },
});
