import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi, type Call } from "../testing/fakeApi";

const ROLES = [
  { code: "administrator", name: "Administrator", permissions: ["users:manage"] },
  { code: "analyst", name: "Analyst", permissions: ["runs:read"] },
  { code: "viewer", name: "Viewer", permissions: ["runs:read"] },
];
const MARIA = { id: 7, email: "maria@example.test", display_name: "Maria P", is_active: true, roles: ["analyst"] };
const NIKOS = { id: 8, email: "nikos@example.test", display_name: "Nikos K", is_active: false, roles: [] };

beforeEach(() => {
  window.history.replaceState(null, "", "/#/admin/users");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function withUsers(users: unknown[] | { status: number }) {
  return fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: ME_ADMIN },
    "GET /api/v1/roles": { status: 200, body: ROLES },
    "GET /api/v1/users": Array.isArray(users) ? { status: 200, body: users } : users,
  });
}

const writes = (calls: Call[]) => calls.filter((c) => c.method !== "GET");

async function manage(name: string) {
  fireEvent.click(await screen.findByRole("button", { name: `Manage ${name}` }));
  return screen.getByRole("region", { name });
}

test("while the users load it says so", async () => {
  withUsers([]);
  render(<App />);

  expect(await screen.findByText("Loading users…")).toBeTruthy();
});

test("with no users yet it says so", async () => {
  withUsers([]);
  render(<App />);

  expect(await screen.findByText("No users yet.")).toBeTruthy();
});

test("when the list cannot be loaded it says so", async () => {
  withUsers({ status: 500 });
  render(<App />);

  expect((await screen.findByRole("alert")).textContent).toBe("The users could not be loaded. Reload to try again.");
});

test("the list shows each user's name, e-mail, roles and status", async () => {
  withUsers([MARIA, NIKOS]);
  render(<App />);

  const table = await screen.findByRole("table", { name: "Users" });
  const rows = within(table).getAllByRole("row").slice(1).map((r) =>
    within(r).getAllByRole("cell").slice(0, 4).map((c) => c.textContent));
  expect(rows).toEqual([
    ["Maria P", "maria@example.test", "Analyst", "Active"],
    ["Nikos K", "nikos@example.test", "None", "Inactive"],
  ]);
});

test("adding a user sends the e-mail, name and chosen roles", async () => {
  const api = withUsers([]);
  api.replies["POST /api/v1/users"] = { status: 201, body: MARIA };
  render(<App />);
  const form = await screen.findByRole("form", { name: "Add a user" });

  fireEvent.change(within(form).getByLabelText("E-mail"), { target: { value: "maria@example.test" } });
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Maria P" } });
  fireEvent.click(await within(form).findByLabelText("Analyst"));
  api.replies["GET /api/v1/users"] = { status: 200, body: [MARIA] };
  fireEvent.submit(within(form).getByRole("button", { name: "Add user" }));

  expect(await screen.findByRole("button", { name: "Manage Maria P" })).toBeTruthy();
  expect(writes(api.calls)).toEqual([{
    method: "POST", path: "/api/v1/users", query: "",
    body: { email: "maria@example.test", display_name: "Maria P", roles: ["analyst"] },
  }]);
});

test("an e-mail already in use is reported on the form", async () => {
  const api = withUsers([]);
  api.replies["POST /api/v1/users"] = { status: 409, body: { title: "That e-mail is already in use" } };
  render(<App />);
  const form = await screen.findByRole("form", { name: "Add a user" });

  fireEvent.change(within(form).getByLabelText("E-mail"), { target: { value: "maria@example.test" } });
  fireEvent.change(within(form).getByLabelText("Name"), { target: { value: "Maria P" } });
  fireEvent.submit(within(form).getByRole("button", { name: "Add user" }));

  expect((await within(form).findByRole("alert")).textContent).toBe("That e-mail is already in use");
});

test("a name can be changed", async () => {
  const api = withUsers([MARIA]);
  api.replies["PATCH /api/v1/users/7"] = { status: 200, body: { ...MARIA, display_name: "Maria Papa" } };
  render(<App />);
  const panel = await manage("Maria P");

  fireEvent.change(within(panel).getByLabelText("Name"), { target: { value: "Maria Papa" } });
  fireEvent.submit(within(panel).getByRole("button", { name: "Save name" }));

  expect(await screen.findByRole("button", { name: "Manage Maria Papa" })).toBeTruthy();
  expect(writes(api.calls)).toEqual([
    { method: "PATCH", path: "/api/v1/users/7", query: "", body: { display_name: "Maria Papa" } },
  ]);
});

test("ticking and unticking a role adds and removes it", async () => {
  const api = withUsers([MARIA]);
  api.replies["POST /api/v1/users/7/roles"] = { status: 200, body: { ...MARIA, roles: ["analyst", "viewer"] } };
  api.replies["DELETE /api/v1/users/7/roles/analyst"] = { status: 200, body: { ...MARIA, roles: ["viewer"] } };
  render(<App />);
  const panel = await manage("Maria P");

  fireEvent.click(await within(panel).findByLabelText("Viewer"));
  await within(panel).findByRole("checkbox", { name: "Viewer", checked: true });
  fireEvent.click(within(panel).getByLabelText("Analyst"));
  await within(panel).findByRole("checkbox", { name: "Analyst", checked: false });

  expect(writes(api.calls)).toEqual([
    { method: "POST", path: "/api/v1/users/7/roles", query: "", body: { role: "viewer" } },
    { method: "DELETE", path: "/api/v1/users/7/roles/analyst", query: "", body: undefined },
  ]);
});

test("a refused role change shows the server's reason and leaves the box as it was", async () => {
  const api = withUsers([MARIA]);
  api.replies["DELETE /api/v1/users/7/roles/analyst"] = {
    status: 409, body: { title: "At least one active administrator must remain" },
  };
  render(<App />);
  const panel = await manage("Maria P");

  fireEvent.click(await within(panel).findByLabelText("Analyst"));

  expect((await within(panel).findByRole("alert")).textContent).toBe(
    "At least one active administrator must remain",
  );
  expect(within(panel).getByRole("checkbox", { name: "Analyst", checked: true })).toBeTruthy();
});

test("deactivating asks once more on the page, then sends it", async () => {
  const api = withUsers([MARIA]);
  api.replies["DELETE /api/v1/users/7"] = { status: 204 };
  render(<App />);
  const panel = await manage("Maria P");

  fireEvent.click(within(panel).getByRole("button", { name: "Deactivate" }));
  expect(writes(api.calls)).toEqual([]);
  api.replies["GET /api/v1/users"] = { status: 200, body: [{ ...MARIA, is_active: false }] };
  fireEvent.click(within(panel).getByRole("button", { name: "Yes, deactivate Maria P" }));

  const table = await screen.findByRole("table", { name: "Users" });
  await within(table).findByText("Inactive");
  expect(writes(api.calls)).toEqual([
    { method: "DELETE", path: "/api/v1/users/7", query: "", body: undefined },
  ]);
});

test("an inactive user can be reactivated", async () => {
  const api = withUsers([NIKOS]);
  api.replies["PATCH /api/v1/users/8"] = { status: 200, body: { ...NIKOS, is_active: true } };
  render(<App />);
  const panel = await manage("Nikos K");

  fireEvent.click(within(panel).getByRole("button", { name: "Reactivate" }));

  await within(await screen.findByRole("table", { name: "Users" })).findByText("Active");
  expect(writes(api.calls)).toEqual([
    { method: "PATCH", path: "/api/v1/users/8", query: "", body: { is_active: true } },
  ]);
});

test("a set-password link is shown once, with a copy button", async () => {
  const api = withUsers([MARIA]);
  const url = "https://portal.example.test/set-password#token=abc";
  api.replies["POST /api/v1/users/7/reset-link"] = {
    status: 200, body: { url, expires_at: "2026-12-23T10:00:00Z" },
  };
  const writeText = vi.fn(async () => {});
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  render(<App />);
  let panel = await manage("Maria P");

  fireEvent.click(within(panel).getByRole("button", { name: "Create a set-password link" }));
  const link = await within(panel).findByLabelText("Set-password link");
  expect((link as HTMLInputElement).value).toBe(url);
  fireEvent.click(within(panel).getByRole("button", { name: "Copy link" }));
  expect(writeText).toHaveBeenCalledWith(url);
  expect(await within(panel).findByText("Copied")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Manage Maria P" }));
  fireEvent.click(screen.getByRole("button", { name: "Manage Maria P" }));
  panel = screen.getByRole("region", { name: "Maria P" });
  expect(within(panel).queryByLabelText("Set-password link")).toBeNull();
});

test("the link's expiry is shown in Athens time", async () => {
  const api = withUsers([MARIA]);
  api.replies["POST /api/v1/users/7/reset-link"] = {
    status: 200, body: { url: "https://portal.example.test/set-password#token=abc", expires_at: "2026-12-23T10:00:00Z" },
  };
  render(<App />);
  const panel = await manage("Maria P");

  fireEvent.click(within(panel).getByRole("button", { name: "Create a set-password link" }));
  expect(await within(panel).findByText(/until 23\/12\/2026 12:00\./)).toBeTruthy();
});

test("the users sort by a header", async () => {
  withUsers([NIKOS, MARIA]);
  render(<App />);
  const table = await screen.findByRole("table", { name: "Users" });
  const names = () => within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
  fireEvent.click(within(table).getByRole("button", { name: "Name" }));
  expect(names()).toEqual(["Maria P", "Nikos K"]);
  fireEvent.click(within(table).getByRole("button", { name: "Name" }));
  expect(names()).toEqual(["Nikos K", "Maria P"]);
});
