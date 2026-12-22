import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const ROLES = [
  { code: "administrator", name: "Administrator", permissions: ["users:manage", "audit:read"] },
  { code: "auditor", name: "Auditor", permissions: ["audit:read"] },
];
const PERMISSIONS = [
  { code: "users:manage", description: "Manage users and their roles" },
  { code: "audit:read", description: "Read the audit log" },
];
const SILENT = {
  key: "silent_unit_days", value: 90, description: "Days without a 3DT report before a unit counts as silent",
  minimum: 1, maximum: 36500, decimals: 0, etag: "e-1",
};
const ALERT = {
  key: "match_pct_alert", value: 0, description: "Match % below which the dashboard warns",
  minimum: 0, maximum: 100, decimals: 2, etag: "e-2",
};

function at(path: string, me: unknown = ME_ADMIN) {
  window.history.replaceState(null, "", `/#/admin/${path}`);
  return fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: me },
    "GET /api/v1/roles": { status: 200, body: ROLES },
    "GET /api/v1/permissions": { status: 200, body: PERMISSIONS },
    "GET /api/v1/settings": { status: 200, body: [SILENT, ALERT] },
  });
}

// --- Roles ---------------------------------------------------------------------------------

test("the roles page shows which role holds which permission, in words as well as marks", async () => {
  at("roles");
  render(<App />);

  const table = await screen.findByRole("table", { name: "Permissions by role" });
  const header = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  expect(header).toEqual(["Permission", "Administrator", "Auditor"]);
  const rows = within(table).getAllByRole("row").slice(1).map((r) =>
    [...within(r).getAllByRole("rowheader"), ...within(r).getAllByRole("cell")].map((c) => c.textContent));
  expect(rows).toEqual([
    ["Manage users and their rolesusers:manage", "✓Yes", "No"],
    ["Read the audit logaudit:read", "✓Yes", "✓Yes"],
  ]);
});

test("the roles page has nothing to edit", async () => {
  at("roles");
  render(<App />);
  await screen.findByRole("table", { name: "Permissions by role" });

  expect(screen.queryAllByRole("checkbox")).toEqual([]);
  expect(screen.queryAllByRole("textbox")).toEqual([]);
});

test("when the roles cannot be loaded it says so", async () => {
  const api = at("roles");
  api.replies["GET /api/v1/roles"] = { status: 500 };
  render(<App />);

  expect((await screen.findByRole("alert")).textContent).toBe("The roles could not be loaded. Reload to try again.");
});

// --- Settings ------------------------------------------------------------------------------

test("each setting shows its description, value and allowed range", async () => {
  at("settings");
  render(<App />);

  const field = await screen.findByLabelText("Days without a 3DT report before a unit counts as silent");
  expect((field as HTMLInputElement).value).toBe("90");
  expect(field.getAttribute("min")).toBe("1");
  expect(field.getAttribute("max")).toBe("36500");
  expect(field.getAttribute("step")).toBe("1");
  expect(screen.getByLabelText("Match % below which the dashboard warns").getAttribute("step")).toBe("0.01");
  expect(screen.getByText("From 1 to 36500")).toBeTruthy();
});

test("saving a setting sends the number with the version it was read at", async () => {
  const api = at("settings");
  api.replies["PATCH /api/v1/settings/silent_unit_days"] = { status: 200, body: { ...SILENT, value: 120, etag: "e-3" } };
  render(<App />);
  const form = await screen.findByRole("form", { name: "silent_unit_days" });

  fireEvent.change(within(form).getByRole("spinbutton"), { target: { value: "120" } });
  fireEvent.submit(within(form).getByRole("button", { name: "Save" }));

  expect((await within(form).findByRole("status")).textContent).toBe("Saved");
  const patch = api.calls.find((c) => c.method === "PATCH");
  expect(patch).toEqual({ method: "PATCH", path: "/api/v1/settings/silent_unit_days", query: "", body: { value: 120 } });
  expect(api.headers.at(-1)?.get("If-Match")).toBe("e-1");
});

test("a value the server refuses shows its reason next to the field", async () => {
  const api = at("settings");
  api.replies["PATCH /api/v1/settings/silent_unit_days"] = {
    status: 422, body: { title: "silent_unit_days must be from 1 to 36500" },
  };
  render(<App />);
  const form = await screen.findByRole("form", { name: "silent_unit_days" });

  fireEvent.change(within(form).getByRole("spinbutton"), { target: { value: "99999" } });
  fireEvent.submit(within(form).getByRole("button", { name: "Save" }));

  expect((await within(form).findByRole("alert")).textContent).toBe("silent_unit_days must be from 1 to 36500");
});

test("a setting someone else changed meanwhile is reloaded, not overwritten", async () => {
  const api = at("settings");
  api.replies["PATCH /api/v1/settings/silent_unit_days"] = { status: 412, body: { title: "changed" } };
  api.replies["GET /api/v1/settings/silent_unit_days"] = { status: 200, body: { ...SILENT, value: 60, etag: "e-9" } };
  render(<App />);
  const form = await screen.findByRole("form", { name: "silent_unit_days" });

  fireEvent.change(within(form).getByRole("spinbutton"), { target: { value: "120" } });
  fireEvent.submit(within(form).getByRole("button", { name: "Save" }));

  expect((await within(form).findByRole("alert")).textContent).toBe(
    "Someone else changed this setting meanwhile. It now shows their value; change it again if you still need to.",
  );
  expect((within(form).getByRole("spinbutton") as HTMLInputElement).value).toBe("60");
});

test("without settings:edit the values are shown but cannot be changed", async () => {
  at("settings", { ...ME_ADMIN, permissions: ["settings:read"] });
  render(<App />);
  const form = await screen.findByRole("form", { name: "silent_unit_days" });

  expect((within(form).getByRole("spinbutton") as HTMLInputElement).readOnly).toBe(true);
  expect(within(form).queryByRole("button", { name: "Save" })).toBeNull();
});

test("with no settings it says so", async () => {
  const api = at("settings");
  api.replies["GET /api/v1/settings"] = { status: 200, body: [] };
  render(<App />);

  expect(await screen.findByText("There are no settings.")).toBeTruthy();
});
