import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

type Reply = { status: number; body?: unknown };
let replies: Record<string, Reply>;
const calls: { method: string; path: string; body?: unknown }[] = [];

beforeEach(() => {
  calls.length = 0;
  replies = {
    "GET /api/v1/auth/me": { status: 401, body: { title: "Not signed in", status: 401 } },
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready", database: "ok" } },
  };
  vi.stubGlobal("fetch", async (input: Request) => {
    const path = new URL(input.url).pathname;
    const body = input.method === "POST" ? await input.clone().json() : undefined;
    calls.push({ method: input.method, path, body });
    const reply = replies[`${input.method} ${path}`] ?? { status: 404 };
    return new Response(reply.body === undefined ? null : JSON.stringify(reply.body), {
      status: reply.status,
      headers: { "content-type": "application/json" },
    });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// users:manage, so the sidebar shows Administration (phase-5 spec: only with a matching permission).
const ME = { id: 1, email: "admin@example.test", display_name: "Administrator", permissions: ["users:manage"] };

test("without a session it shows the sign-in form, not the app", async () => {
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("signing in posts the credentials and then shows the sidebar", async () => {
  render(<App />);
  await screen.findByRole("heading", { name: "Sign in" });
  replies["POST /api/v1/auth/login"] = { status: 204 };
  replies["GET /api/v1/auth/me"] = { status: 200, body: ME };

  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "admin@example.test" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "pw-1234567890" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

  // The menu lists only what the role opens (phase-6 spec); this user holds users:manage alone.
  const nav = await screen.findByRole("navigation", { name: "Main" });
  expect(nav.textContent).toContain("Administration");
  for (const item of ["Reconciliation", "Cases", "Rules & mappings"]) expect(nav.textContent).not.toContain(item);
  expect(calls).toContainEqual({
    method: "POST",
    path: "/api/v1/auth/login",
    body: { email: "admin@example.test", password: "pw-1234567890" },
  });
  expect(screen.getByText("admin@example.test")).toBeTruthy();
});

test("a wrong password shows an error and stays on the form", async () => {
  render(<App />);
  await screen.findByRole("heading", { name: "Sign in" });
  replies["POST /api/v1/auth/login"] = { status: 401, body: { title: "Wrong email or password" } };

  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.test" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "nope" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

  expect((await screen.findByRole("alert")).textContent).toContain("Wrong email or password");
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("the shell says so when the API is not ready, and nothing while it is", async () => {
  replies["GET /api/v1/auth/me"] = { status: 200, body: ME };
  const { unmount } = render(<App />);
  await screen.findByRole("navigation", { name: "Main" });
  expect(screen.queryByText(/^API/)).toBeNull();
  unmount();

  replies["GET /api/v1/health/ready"] = { status: 503, body: { status: "not ready" } };
  render(<App />);
  expect(await screen.findByText("API not ready")).toBeTruthy();
});

test("when the API cannot be reached it says so instead of loading forever", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  render(<App />);

  expect((await screen.findByRole("alert")).textContent).toContain("Cannot reach the API");
});
