import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { api } from "./client";

let seen: Request[];

beforeEach(() => {
  seen = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    seen.push(input);
    return new Response(null, { status: 204 });
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "portal_csrf=; max-age=0; path=/";
});

test("a write sends the CSRF cookie's value in X-CSRF-Token", async () => {
  document.cookie = "portal_csrf=abc123; path=/";

  await api.POST("/api/v1/auth/logout");

  expect(seen[0]?.headers.get("X-CSRF-Token")).toBe("abc123");
});

test("a read sends no X-CSRF-Token", async () => {
  document.cookie = "portal_csrf=abc123; path=/";

  await api.GET("/api/v1/auth/me");

  expect(seen[0]?.headers.has("X-CSRF-Token")).toBe(false);
});

test("a write with no CSRF cookie sends no header (the server answers 401 or 403)", async () => {
  await api.POST("/api/v1/auth/logout");

  expect(seen[0]?.headers.has("X-CSRF-Token")).toBe(false);
});
