import { setLanguage } from "../i18n";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { dashboardsChanged } from "../dashboards/events";
import { Sidebar } from "./Sidebar";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// Each role's permissions, copied by hand from backend/app/auth/permissions.py (ROLES).
const READ = ["periods:read", "imports:read", "profiles:read", "jobs:read", "runs:read"];
const OWN_DASHBOARDS = ["dashboards:read", "dashboards:create", "dashboards:share"];
const REVIEW_READ = ["cases:read", "rules:read", "mappings:read"];
const REVIEW_WORK = [...REVIEW_READ, "cases:work", "mappings:edit"];
const ROLES: Record<string, string[]> = {
  administrator: ["users:manage", "periods:read", "periods:create", "imports:read", "imports:create",
    "imports:confirm", "imports:download", "profiles:read", "jobs:read", "runs:read", "runs:create",
    "runs:publish", "periods:lock", "periods:unlock", "exports:create", "lists:export", "roles:read", "settings:read",
    "settings:edit", "audit:read", "dashboards:read", "dashboards:create", "dashboards:share",
    "dashboards:edit_default", ...REVIEW_WORK, "rules:edit"],
  billing_manager: [...READ, "periods:create", "imports:create", "imports:confirm", "imports:download",
    "runs:create", "runs:publish", "periods:lock", "exports:create", "lists:export", "roles:read", "settings:read",
    ...OWN_DASHBOARDS, ...REVIEW_WORK, "rules:edit"],
  analyst: [...READ, "imports:create", "runs:create", "exports:create", "lists:export", ...OWN_DASHBOARDS, ...REVIEW_WORK],
  viewer: ["periods:read", "runs:read", ...OWN_DASHBOARDS],
  operations: ["periods:read", "runs:read", "lists:export", ...OWN_DASHBOARDS],
  auditor: [...READ, "roles:read", "audit:read", "dashboards:read", ...REVIEW_READ],
};

// Plan 7.1 order.
const ALL = ["Dashboards", "Reconciliation", "Customers", "Devices", "Cases", "Trends", "Imports",
  "Rules & mappings", "Administration"];
const EXPECTED: Record<string, string[]> = {
  administrator: ALL,
  billing_manager: ALL,
  analyst: ALL.filter((x) => x !== "Administration"),
  viewer: ["Dashboards", "Reconciliation", "Customers", "Devices", "Trends"],
  operations: ["Dashboards", "Reconciliation", "Customers", "Devices", "Trends"],
  auditor: ALL,
};

function entries(): string[] {
  const nav = screen.getByRole("navigation", { name: "Main" });
  return within(nav).getAllByRole("link").map((a) => a.textContent ?? "")
    .filter((name) => ALL.includes(name));
}

test.each(Object.keys(ROLES))("the %s sees exactly the screens their role opens", (role) => {
  fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES[role]! }} />);
  expect(entries()).toEqual(EXPECTED[role]);
});

test("the current screen is marked, and links keep the period, run and filters", () => {
  window.history.replaceState(null, "", "/#/customers?period=2026-11&run=12&region=Greece");
  fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.analyst! }} />);
  const nav = screen.getByRole("navigation", { name: "Main" });
  expect(within(nav).getByRole("link", { name: "Customers" }).getAttribute("aria-current")).toBe("page");
  expect(within(nav).getByRole("link", { name: "Devices" }).getAttribute("aria-current")).toBeNull();
  expect(within(nav).getByRole("link", { name: "Devices" }).getAttribute("href"))
    .toBe("#/devices?period=2026-11&run=12&region=Greece");
});

test("the user's dashboards are listed as own, shared with me and default", async () => {
  window.history.replaceState(null, "", "/#/dashboards?period=2026-11&run=12");
  fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [
    { id: 1, name: "Monthly review", kind: "default", owner_id: null, editable: false },
    { id: 4, name: "My customers", kind: "own", owner_id: 1, editable: true },
    { id: 6, name: "Team view", kind: "shared", owner_id: 2, editable: false },
  ] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.analyst! }} />);

  for (const [group, name, id] of [["Own", "My customers", 4], ["Shared with me", "Team view", 6],
    ["Default", "Monthly review", 1]] as const) {
    const list = await screen.findByRole("list", { name: group });
    expect(within(list).getByRole("link", { name }).getAttribute("href"))
      .toBe(`#/dashboards/${id}?period=2026-11&run=12`);
  }
});

test("a group with no dashboards is not shown, and a failed list leaves the sidebar working", async () => {
  fakeApi({ "GET /api/v1/dashboards": { status: 500 } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.viewer! }} />);
  expect(screen.getByRole("link", { name: "Dashboards" })).toBeTruthy();
  expect(screen.queryByRole("list", { name: "Own" })).toBeNull();
});

test("the sidebar collapses and remembers it", () => {
  fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.viewer! }} />);
  const toggle = screen.getByRole("button", { name: "Collapse the menu" });
  expect(toggle.getAttribute("aria-expanded")).toBe("true");

  fireEvent.click(toggle);
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(toggle.getAttribute("aria-label")).toBe("Expand the menu");
  expect(localStorage.getItem("portal.sidebar")).toBe("closed");
  cleanup();

  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.viewer! }} />);
  expect(screen.getByRole("button", { name: "Expand the menu" }).getAttribute("aria-expanded")).toBe("false");
});

test("the dashboard list is read again when a dashboard is copied, deleted or reset", async () => {
  const api = fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.analyst! }} />);
  await waitFor(() => expect(api.calls).toHaveLength(1));
  api.replies["GET /api/v1/dashboards"] = { status: 200, body: [{ id: 9, name: "My copy", kind: "own", owner_id: 1, editable: true }] };
  act(() => dashboardsChanged());
  expect(await screen.findByRole("link", { name: "My copy" })).toBeTruthy();
});

test("the ready-made dashboards have their own group, named in the reader's language", async () => {
  fakeApi({ "GET /api/v1/dashboards": { status: 200, body: [
    { id: 1, name: "Default", kind: "default", owner_id: null, editable: true, team: null },
    { id: 5, name: "Sales", kind: "team", owner_id: null, editable: false, team: "sales" },
  ] } });
  render(<Sidebar me={{ ...ME_ADMIN, permissions: ROLES.operations! }} />);
  const group = await screen.findByRole("list", { name: "Ready-made" });
  expect(within(group).getByRole("link", { name: "Sales" }).getAttribute("href")).toContain("/dashboards/5");
  setLanguage("el");
  try {
    expect(await screen.findByRole("link", { name: "Πωλήσεις" })).toBeTruthy();
  } finally {
    setLanguage("en");
  }
});
