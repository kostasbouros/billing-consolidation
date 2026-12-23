// A stand-in for the API in screen tests: replies keyed by "METHOD /path", every call recorded.
import { vi } from "vitest";

export type Reply = { status: number; body?: unknown; headers?: Record<string, string> };
export type Call = { method: string; path: string; query: string; body?: unknown };

export function fakeApi(initial: Record<string, Reply> = {}) {
  const replies: Record<string, Reply> = { ...initial };
  const calls: Call[] = [];
  const headers: Headers[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    const text = input.method === "GET" ? "" : await input.clone().text();
    headers.push(input.headers);
    calls.push({
      method: input.method,
      path: url.pathname,
      query: url.search,
      body: text ? JSON.parse(text) : undefined,
    });
    const reply = replies[`${input.method} ${url.pathname}`] ?? { status: 404 };
    return new Response(reply.body === undefined ? null : JSON.stringify(reply.body), {
      status: reply.status,
      headers: { "content-type": "application/json", ...reply.headers },
    });
  });
  return { replies, calls, headers };
}

export const ME_ADMIN = {
  id: 1,
  email: "admin@example.test",
  display_name: "Administrator",
  permissions: ["users:manage", "roles:read", "settings:read", "settings:edit", "texts:edit", "audit:read"],
  csrf_token: "csrf",
  mfa: "ok" as const,
};
