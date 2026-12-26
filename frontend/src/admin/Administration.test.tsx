import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const VIEWER = { ...ME_ADMIN, email: "viewer@example.test", permissions: ["periods:read", "runs:read"] };
const AUDITOR = { ...ME_ADMIN, email: "auditor@example.test", permissions: ["roles:read", "audit:read"] };

function signedInAs(me: unknown) {
  return fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: me },
    "GET /api/v1/users": { status: 200, body: [] },
    "GET /api/v1/roles": { status: 200, body: [] },
    "GET /api/v1/permissions": { status: 200, body: [] },
    "GET /api/v1/settings": { status: 200, body: [] },
    "GET /api/v1/audit-log": { status: 200, body: { items: [], next_cursor: null } },
  });
}

test("the sidebar shows Administration only to someone with an administration permission", async () => {
  signedInAs(VIEWER);
  render(<App />);

  const nav = await screen.findByRole("navigation", { name: "Main" });
  expect(within(nav).queryByRole("link", { name: "Administration" })).toBeNull();
});

test("the administration tabs are only the ones the user may open", async () => {
  window.history.replaceState(null, "", "/#/admin");
  signedInAs(AUDITOR);
  render(<App />);

  const tabs = await screen.findByRole("navigation", { name: "Administration" });
  expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Roles", "Audit log"]);
});

test("an administrator sees every administration tab", async () => {
  window.history.replaceState(null, "", "/#/admin");
  signedInAs(ME_ADMIN);
  render(<App />);

  const tabs = await screen.findByRole("navigation", { name: "Administration" });
  expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual([
    "Users", "Roles", "Settings", "Translations", "Audit log",
  ]);
});

test("opening a page you may not see by its address says so and loads nothing", async () => {
  window.history.replaceState(null, "", "/#/admin/users");
  const api = signedInAs(AUDITOR);
  render(<App />);

  expect(await screen.findByRole("heading", { name: "No access" })).toBeTruthy();
  expect(api.calls.map((c) => c.path)).not.toContain("/api/v1/users");
});

test("a viewer who types the administration address gets no access", async () => {
  window.history.replaceState(null, "", "/#/admin");
  signedInAs(VIEWER);
  render(<App />);

  expect(await screen.findByRole("heading", { name: "No access" })).toBeTruthy();
});

test("a billing manager opens Distributors, the only page they may edit", async () => {
  window.history.replaceState(null, "", "/#/admin");
  const api = signedInAs({ ...ME_ADMIN, permissions: ["periods:read", "runs:read", "distributors:edit"] });
  api.replies["GET /api/v1/distributors"] = { status: 200, body: [] };
  render(<App />);
  const tabs = await screen.findByRole("navigation", { name: "Administration" });
  expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Distributors"]);
  expect(await screen.findByLabelText("New distributor")).toBeTruthy();
});
