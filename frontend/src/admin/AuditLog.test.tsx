import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

const RENAME = {
  id: 42, at: "2026-12-05T10:15:30Z", actor_id: 1, action: "user.update", entity: "user", entity_id: "7",
  before: { display_name: "Maria" }, after: { display_name: "Maria P" }, ip: "10.0.0.5", user_agent: "Firefox",
};
const FAILED = {
  id: 41, at: "2026-12-05T09:00:00Z", actor_id: null, action: "auth.login_failed", entity: "login_attempt",
  entity_id: null, before: null, after: { email_hash: "ab12", succeeded: false }, ip: null, user_agent: null,
};

beforeEach(() => {
  window.history.replaceState(null, "", "/#/admin/audit");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function withEntries(reply: { status: number; body?: unknown }) {
  return fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: ME_ADMIN },
    "GET /api/v1/audit-log": reply,
  });
}

const auditQueries = (calls: { path: string; query: string }[]) =>
  calls.filter((c) => c.path === "/api/v1/audit-log").map((c) => new URLSearchParams(c.query));

test("while the entries load it says so", async () => {
  withEntries({ status: 200, body: { items: [], next_cursor: null } });
  render(<App />);

  expect(await screen.findByText("Loading the audit log…")).toBeTruthy();
});

test("with nothing matching it says so", async () => {
  withEntries({ status: 200, body: { items: [], next_cursor: null } });
  render(<App />);

  expect(await screen.findByText("No entries match.")).toBeTruthy();
});

test("when the log cannot be loaded it says so", async () => {
  withEntries({ status: 500 });
  render(<App />);

  expect((await screen.findByRole("alert")).textContent).toBe("The audit log could not be loaded. Try again.");
});

test("each entry shows its time in UTC, who, what and on which record", async () => {
  withEntries({ status: 200, body: { items: [RENAME, FAILED], next_cursor: null } });
  render(<App />);

  const table = await screen.findByRole("table", { name: "Audit log" });
  const rows = within(table).getAllByRole("row").slice(1).map((r) =>
    within(r).getAllByRole("cell").slice(0, 4).map((c) => c.textContent));
  expect(rows).toEqual([
    ["2026-12-05 10:15:30", "User 1", "user.update", "user 7"],
    ["2026-12-05 09:00:00", "No one signed in", "auth.login_failed", "login_attempt"],
  ]);
});

test("an entry's detail shows the before and after side by side, with where it came from", async () => {
  withEntries({ status: 200, body: { items: [RENAME], next_cursor: null } });
  render(<App />);

  fireEvent.click(await screen.findByRole("button", { name: "Details of entry 42" }));

  const detail = screen.getByRole("region", { name: "Entry 42" });
  expect(within(detail).getByLabelText("Before").textContent).toContain('"display_name": "Maria"');
  expect(within(detail).getByLabelText("After").textContent).toContain('"display_name": "Maria P"');
  expect(detail.textContent).toContain("10.0.0.5");
  expect(detail.textContent).toContain("Firefox");
});

test("a side that does not exist says so instead of showing null", async () => {
  withEntries({ status: 200, body: { items: [FAILED], next_cursor: null } });
  render(<App />);

  fireEvent.click(await screen.findByRole("button", { name: "Details of entry 41" }));

  expect(within(screen.getByRole("region", { name: "Entry 41" })).getByLabelText("Before").textContent)
    .toBe("Nothing (the record did not exist)");
});

test("the filters are sent as the API's query, with whole UTC days", async () => {
  const api = withEntries({ status: 200, body: { items: [], next_cursor: null } });
  render(<App />);
  await screen.findByText("No entries match.");
  const form = screen.getByRole("form", { name: "Filter the audit log" });

  fireEvent.change(within(form).getByLabelText("Action"), { target: { value: "user.update" } });
  fireEvent.change(within(form).getByLabelText("Record type"), { target: { value: "user" } });
  fireEvent.change(within(form).getByLabelText("User id"), { target: { value: "1" } });
  fireEvent.change(within(form).getByLabelText("From (UTC)"), { target: { value: "2026-12-01" } });
  fireEvent.change(within(form).getByLabelText("To (UTC, included)"), { target: { value: "2026-12-05" } });
  fireEvent.submit(within(form).getByRole("button", { name: "Apply" }));

  await vi.waitFor(() => expect(auditQueries(api.calls)).toHaveLength(2));
  const query = auditQueries(api.calls)[1]!;
  expect(Object.fromEntries(query)).toEqual({
    action: "user.update",
    entity: "user",
    actor_id: "1",
    since: "2026-12-01T00:00:00Z",
    until: "2026-12-06T00:00:00Z",
    limit: "50",
  });
});

test("older entries load below with the page's cursor, and the button goes once there are no more", async () => {
  const api = withEntries({ status: 200, body: { items: [RENAME], next_cursor: "c-1" } });
  render(<App />);
  await screen.findByRole("button", { name: "Details of entry 42" });
  api.replies["GET /api/v1/audit-log"] = { status: 200, body: { items: [FAILED], next_cursor: null } };

  fireEvent.click(screen.getByRole("button", { name: "Older entries" }));

  expect(await screen.findByRole("button", { name: "Details of entry 41" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Details of entry 42" })).toBeTruthy();
  expect(auditQueries(api.calls).at(-1)?.get("cursor")).toBe("c-1");
  expect(screen.queryByRole("button", { name: "Older entries" })).toBeNull();
});
