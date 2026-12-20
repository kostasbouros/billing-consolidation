// The only way the front end calls the API (CLAUDE.md). Types come from `npm run gen:api`.
import createClient from "openapi-fetch";
import type { paths } from "./schema";

export const api = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? "",
  credentials: "same-origin",
  // Look fetch up per call, so a replaced global (tests, polyfills) is used.
  fetch: (request: Request) => globalThis.fetch(request),
});
