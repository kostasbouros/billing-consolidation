import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { DashboardScreen } from "./DashboardScreen";
import { ANALYST, board, dashboards } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const VIEWER = { ...ANALYST, id: 4, permissions: ["dashboards:read", "dashboards:create", "dashboards:share", "runs:read"] };
const AUDITOR = { ...ANALYST, id: 5, permissions: ["dashboards:read", "runs:read"] };
const SHARED = board(7, { kind: "shared", owner_id: 2, editable: false });
const GRANTEES = {
  users: [{ id: 2, display_name: "Maria P" }, { id: 6, display_name: "Nikos K" }],
  roles: [{ code: "analyst", name: "Analyst" }, { code: "viewer", name: "Viewer" }],
};

function seen(api: ReturnType<typeof dashboards>, method: string, path: string) {
  return api.calls.filter((c) => c.method === method && c.path === path);
}

test("an Auditor has no Copy, Share or Delete", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: SHARED, headers: { ETag: '"b7"' } };
  render(<DashboardScreen me={AUDITOR} />);
  await screen.findByRole("heading", { level: 1, name: "Board 7" });
  for (const name of ["Copy", "Share", "Delete", "Reset to the default"]) {
    expect(screen.queryByRole("button", { name }), name).toBeNull();
  }
});

test("a Viewer copies a dashboard shared with them and lands on the copy", async () => {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: SHARED, headers: { ETag: '"b7"' } };
  api.replies["POST /api/v1/dashboards/7/copy"] = { status: 201, body: board(11, { name: "My board" }), headers: { ETag: '"n11"' } };
  api.replies["GET /api/v1/dashboards/11"] = { status: 200, body: board(11, { name: "My board" }), headers: { ETag: '"n11"' } };
  render(<DashboardScreen me={VIEWER} />);
  expect(screen.queryByRole("button", { name: "Share" })).toBeNull(); // not theirs to share
  fireEvent.click(await screen.findByRole("button", { name: "Copy" }));
  const name = screen.getByLabelText("Name of the copy") as HTMLInputElement;
  expect(name.value).toBe("Copy of Board 7");
  fireEvent.change(name, { target: { value: "My board" } });
  fireEvent.click(screen.getByRole("button", { name: "Make the copy" }));
  expect(await screen.findByRole("heading", { level: 1, name: "My board" })).toBeTruthy();
  expect(seen(api, "POST", "/api/v1/dashboards/7/copy")[0]!.body).toEqual({ name: "My board" });
  expect(window.location.hash).toBe("#/dashboards/11?period=2026-11&run=12");
});

test("Delete asks first, then deletes and goes to the default", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["DELETE /api/v1/dashboards/7"] = { status: 204 };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  expect(seen(api, "DELETE", "/api/v1/dashboards/7")).toHaveLength(0);
  const ask = screen.getByRole("group", { name: "Delete Board 7?" });
  fireEvent.click(within(ask).getByRole("button", { name: "Delete" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Default" })).toBeTruthy();
  expect(seen(api, "DELETE", "/api/v1/dashboards/7")).toHaveLength(1);
  expect(window.location.hash).toBe("#/dashboards?run=12");
});

test("changing one's mind about Delete sends nothing", async () => {
  const api = dashboards("/dashboards/7?run=12");
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
  fireEvent.click(within(screen.getByRole("group", { name: "Delete Board 7?" })).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("group", { name: "Delete Board 7?" })).toBeNull();
  expect(seen(api, "DELETE", "/api/v1/dashboards/7")).toHaveLength(0);
});

test("the default and someone else's dashboard can't be deleted or shared", async () => {
  dashboards("/dashboards?run=12");
  render(<DashboardScreen me={ANALYST} />);
  await screen.findByRole("heading", { level: 1, name: "Default" });
  expect(screen.queryByRole("button", { name: "Delete" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Share" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Reset to the default" })).toBeNull(); // the system default itself
});

test("the user's own copy of the default resets, after asking, back to the system default", async () => {
  const api = dashboards("/dashboards?run=12");
  api.replies["GET /api/v1/dashboards"] = { status: 200, body: [{ id: 9, name: "Default", kind: "default", owner_id: 3, editable: true }] };
  api.replies["GET /api/v1/dashboards/9"] = { status: 200, body: board(9, { kind: "default", name: "Default", owner_id: 3 }), headers: { ETag: '"c9"' } };
  api.replies["POST /api/v1/dashboards/9/reset"] = { status: 204 };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Reset to the default" }));
  api.replies["GET /api/v1/dashboards"] = { status: 200, body: [{ id: 1, name: "Default", kind: "default", owner_id: null, editable: true }] };
  fireEvent.click(within(screen.getByRole("group", { name: "Reset to the default?" })).getByRole("button", { name: "Reset" }));
  await waitFor(() => expect(seen(api, "GET", "/api/v1/dashboards/1")).toHaveLength(1));
  expect(seen(api, "POST", "/api/v1/dashboards/9/reset")).toHaveLength(1);
});

test("the owner shares with a role and sees who it is shared with", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["GET /api/v1/dashboards/grantees"] = { status: 200, body: GRANTEES };
  api.replies["GET /api/v1/dashboards/7/shares"] = { status: 200, body: [
    { id: 30, grantee_user_id: 2, grantee_role: null, granted_at: "2026-12-20T10:00:00Z" },
  ] };
  api.replies["POST /api/v1/dashboards/7/shares"] = { status: 201, body: { id: 31, grantee_user_id: null, grantee_role: "viewer", granted_at: "2026-12-22T10:00:00Z" } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Share" }));
  const panel = await screen.findByRole("region", { name: "Share Board 7" });
  const list = await within(panel).findByRole("list", { name: "Shared with" });
  expect(within(list).getAllByRole("listitem").map((i) => i.firstChild?.textContent)).toEqual(["Maria P"]);
  const pick = within(panel).getByLabelText("Share with");
  expect([...pick.querySelectorAll("optgroup")].map((g) => [g.label, [...g.children].map((o) => o.textContent)])).toEqual([
    ["People", ["Maria P", "Nikos K"]], ["Roles", ["Analyst", "Viewer"]],
  ]);
  fireEvent.change(pick, { target: { value: "role:viewer" } });
  fireEvent.click(within(panel).getByRole("button", { name: "Add" }));
  expect(await within(list).findByText("Everyone with the role Viewer")).toBeTruthy();
  expect(seen(api, "POST", "/api/v1/dashboards/7/shares")[0]!.body).toEqual({ role: "viewer" });
});

test("a person is shared with by id, and a share can be taken back", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["GET /api/v1/dashboards/grantees"] = { status: 200, body: GRANTEES };
  api.replies["GET /api/v1/dashboards/7/shares"] = { status: 200, body: [
    { id: 30, grantee_user_id: 2, grantee_role: null, granted_at: "2026-12-20T10:00:00Z" },
  ] };
  api.replies["POST /api/v1/dashboards/7/shares"] = { status: 201, body: { id: 32, grantee_user_id: 6, grantee_role: null, granted_at: "2026-12-22T10:00:00Z" } };
  api.replies["DELETE /api/v1/dashboards/7/shares/30"] = { status: 204 };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Share" }));
  const panel = await screen.findByRole("region", { name: "Share Board 7" });
  const list = await within(panel).findByRole("list", { name: "Shared with" });
  fireEvent.change(within(panel).getByLabelText("Share with"), { target: { value: "user:6" } });
  fireEvent.click(within(panel).getByRole("button", { name: "Add" }));
  expect(await within(list).findByText("Nikos K")).toBeTruthy();
  expect(seen(api, "POST", "/api/v1/dashboards/7/shares")[0]!.body).toEqual({ user_id: 6 });
  fireEvent.click(within(panel).getByRole("button", { name: "Stop sharing with Maria P" }));
  await waitFor(() => expect(within(list).queryByText("Maria P")).toBeNull());
  expect(seen(api, "DELETE", "/api/v1/dashboards/7/shares/30")).toHaveLength(1);
});

test("a refused share shows the server's words", async () => {
  const api = dashboards("/dashboards/7?run=12");
  api.replies["GET /api/v1/dashboards/grantees"] = { status: 200, body: GRANTEES };
  api.replies["GET /api/v1/dashboards/7/shares"] = { status: 200, body: [] };
  api.replies["POST /api/v1/dashboards/7/shares"] = { status: 409, body: { title: "Already shared with them", status: 409 } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Share" }));
  const panel = await screen.findByRole("region", { name: "Share Board 7" });
  await within(panel).findByRole("option", { name: "Maria P" });
  fireEvent.click(within(panel).getByRole("button", { name: "Add" }));
  expect((await within(panel).findByRole("alert")).textContent).toBe("Already shared with them");
});

test("a new dashboard is made empty, by name, and opens", async () => {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  const made = board(11, { name: "Mine", layout: { widgets: [] } });
  api.replies["POST /api/v1/dashboards"] = { status: 201, body: made, headers: { ETag: '"n11"' } };
  api.replies["GET /api/v1/dashboards/11"] = { status: 200, body: made, headers: { ETag: '"n11"' } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "New dashboard" }));
  const name = screen.getByLabelText("Name of the new dashboard") as HTMLInputElement;
  expect([name.maxLength, name.required]).toEqual([100, true]);
  fireEvent.change(name, { target: { value: " Mine " } });
  fireEvent.click(screen.getByRole("button", { name: "Create" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Mine" })).toBeTruthy();
  expect(screen.getByText("This dashboard has no widgets yet.")).toBeTruthy();
  expect(seen(api, "POST", "/api/v1/dashboards")[0]!.body).toEqual({ name: "Mine", layout: { widgets: [] } });
});

test("the owner renames a dashboard with its version tag; no one else is offered it", async () => {
  const api = dashboards("/dashboards/7?period=2026-11&run=12");
  api.replies["PATCH /api/v1/dashboards/7"] = { status: 200, body: board(7, { name: "Weekly" }), headers: { ETag: '"b8"' } };
  render(<DashboardScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Rename" }));
  const name = screen.getByLabelText("New name") as HTMLInputElement;
  expect([name.value, name.maxLength]).toEqual(["Board 7", 100]);
  fireEvent.change(name, { target: { value: "Weekly" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Weekly" })).toBeTruthy();
  const i = api.calls.findIndex((c) => c.method === "PATCH");
  expect(api.calls[i]!.body).toEqual({ name: "Weekly" });
  expect(api.headers[i]!.get("If-Match")).toBe('"b7"');
  cleanup();
  api.replies["GET /api/v1/dashboards/7"] = { status: 200, body: SHARED, headers: { ETag: '"b7"' } };
  render(<DashboardScreen me={VIEWER} />);
  await screen.findByRole("button", { name: "Copy" });
  expect(screen.queryByRole("button", { name: "Rename" })).toBeNull();
});
