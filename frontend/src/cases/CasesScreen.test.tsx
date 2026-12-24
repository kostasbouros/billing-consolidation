import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { CasesScreen } from "./CasesScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const WORKER = { ...ME_ADMIN, id: 3, permissions: ["cases:read", "cases:work", "dashboards:read"] };
const READER = { ...ME_ADMIN, id: 6, permissions: ["cases:read"] };
const aCase = (id: number, key: string, more: object = {}) => ({
  id, subject_type: "device", subject_key: key, opened_in_period: "2026-11-01", state: "open",
  assignee_id: null, assignee_name: null, due_date: null, resolution_code: null,
  periods: ["2026-11-01", "2026-12-01"], updated_at: "2026-12-20T10:00:00Z", ...more,
});
const LIST = { items: [aCase(1, "D2"), aCase(2, "D3", { assignee_id: 9, assignee_name: "Maria" })], next_cursor: null };
const GRANTEES = { users: [{ id: 9, display_name: "Maria" }], roles: [] };
const DETAIL = {
  ...aCase(1, "D2"),
  history: [
    { period: "2026-11-01", run_id: 4, outcome: "unexplained" },
    { period: "2026-12-01", run_id: 7, outcome: "unexplained" },
  ],
  notes: [],
  events: [{ from_state: null, to_state: "open", actor_id: 2, actor_name: "Kostas", at: "2026-12-20T10:00:00Z" }],
};

function openAt(hash: string, me = WORKER) {
  window.history.replaceState(null, "", `/#${hash}`);
  render(<CasesScreen me={me} />);
}

test("open cases are grouped by assignee and list their months", async () => {
  const api = fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
  });
  openAt("/cases");
  const table = await screen.findByRole("table");
  const groups = within(table).getAllByRole("rowgroup").slice(1);
  expect(groups.map((g) => within(g).getAllByRole("row")[0]!.textContent)).toEqual(["Unassigned (1)", "Maria (1)"]);
  expect(within(table).getAllByText("November 2026, December 2026")).toHaveLength(2);
  expect(api.calls.find((c) => c.path === "/api/v1/cases")?.query).toContain("state=open");
});

test("bulk resolve sends the picked cases with a reason, then reloads", async () => {
  const api = fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "POST /api/v1/cases/bulk": { status: 200, body: { updated: 2 } },
  });
  openAt("/cases");
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select D2" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Select D3" }));
  const bar = screen.getByRole("group", { name: "2 selected" });
  const resolve = within(bar).getByRole("button", { name: "Resolve" });
  expect(resolve).toHaveProperty("disabled", true); // no reason yet
  fireEvent.change(within(bar).getByLabelText("Reason"), { target: { value: "not_billable" } });
  fireEvent.click(resolve);
  await waitFor(() => expect(api.calls.filter((c) => c.path === "/api/v1/cases")).toHaveLength(2));
  const sent = api.calls.find((c) => c.path === "/api/v1/cases/bulk")?.body;
  expect(sent).toEqual({ ids: [1, 2], state: "resolved", resolution_code: "not_billable" });
});

test("a refused bulk change says nothing was changed", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "POST /api/v1/cases/bulk": { status: 409, body: { title: "x" } },
  });
  openAt("/cases");
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select D2" }));
  fireEvent.click(screen.getByRole("button", { name: "Assign" }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/Nothing was changed/);
});

test("a reader sees the queue without checkboxes or bulk actions", async () => {
  fakeApi({ "GET /api/v1/cases": { status: 200, body: LIST } });
  openAt("/cases", READER);
  await screen.findByRole("table");
  expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
});

test("the drawer shows the months, adds a note and resolves with a reason", async () => {
  const api = fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "GET /api/v1/cases/1": { status: 200, body: DETAIL },
    "POST /api/v1/cases/1/notes": { status: 201, body: {} },
    "PATCH /api/v1/cases/1": { status: 200, body: {} },
  });
  openAt("/cases/1");
  const drawer = await screen.findByRole("dialog", { name: "Device D2" });
  const months = within(drawer).getByRole("region", { name: "Months" });
  expect(within(months).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "November 2026: Unexplained", "December 2026: Unexplained",
  ]);
  fireEvent.change(within(drawer).getByLabelText("New note"), { target: { value: "Asked the reseller" } });
  fireEvent.click(within(drawer).getByRole("button", { name: "Add note" }));
  await waitFor(() => expect(api.calls.some((c) => c.path === "/api/v1/cases/1/notes")).toBe(true));
  expect(api.calls.find((c) => c.path === "/api/v1/cases/1/notes")?.body).toEqual({ body: "Asked the reseller" });

  fireEvent.change(within(drawer).getByLabelText("State"), { target: { value: "resolved" } });
  const save = within(drawer).getByRole("button", { name: "Save" });
  expect(save).toHaveProperty("disabled", true);
  fireEvent.change(within(drawer).getByLabelText("Reason"), { target: { value: "billed_in_ax" } });
  fireEvent.click(save);
  await waitFor(() => expect(api.calls.some((c) => c.method === "PATCH")).toBe(true));
  expect(api.calls.find((c) => c.method === "PATCH")?.body).toEqual({ state: "resolved", resolution_code: "billed_in_ax" });
});

test("adding a note keeps a state and reason picked but not yet saved", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "GET /api/v1/cases/1": { status: 200, body: DETAIL },
    "POST /api/v1/cases/1/notes": { status: 201, body: {} },
  });
  openAt("/cases/1");
  const drawer = await screen.findByRole("dialog", { name: "Device D2" });
  fireEvent.change(within(drawer).getByLabelText("State"), { target: { value: "resolved" } });
  fireEvent.change(within(drawer).getByLabelText("Reason"), { target: { value: "billed_in_ax" } });
  fireEvent.change(within(drawer).getByLabelText("New note"), { target: { value: "Checked" } });
  fireEvent.click(within(drawer).getByRole("button", { name: "Add note" }));
  await waitFor(() => expect((within(drawer).getByLabelText("New note") as HTMLTextAreaElement).value).toBe(""));
  expect((within(drawer).getByLabelText("State") as HTMLSelectElement).value).toBe("resolved");
  expect((within(drawer).getByLabelText("Reason") as HTMLSelectElement).value).toBe("billed_in_ax");
});
