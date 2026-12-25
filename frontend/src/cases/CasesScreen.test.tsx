import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { device } from "../devices/testing";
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
  periods: ["2026-11-01", "2026-12-01"], waiting: [], updated_at: "2026-12-20T10:00:00Z", subject_name: null, unit_name: null, ...more,
});
const LIST = {
  items: [
    aCase(1, "D2", { subject_name: "ACME FLEET", unit_name: "ABC-1234" }),
    aCase(2, "D3", { assignee_id: 9, assignee_name: "Maria" }),
  ],
  next_cursor: null,
};
const GRANTEES = { users: [{ id: 9, display_name: "Maria" }], roles: [] };
const DETAIL = {
  ...aCase(1, "D2", { subject_name: "ACME FLEET", unit_name: "ABC-1234" }),
  seen_in_period: "2026-12-01",
  device: device("D2", {
    td_company: "ACME FLEET", td_unit_name: "ABC-1234", td_invoice_no: "27032",
    unexplained_group: "company_in_ax", unit_status: "Inactive",
  }),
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

test("the list names each case's company and unit, so a case can be found without opening it", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
  });
  openAt("/cases");
  const table = await screen.findByRole("table");
  const header = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  expect(header).toContain("Company");
  expect(header).toContain("Unit name");
  const d2 = within(table).getByRole("link", { name: "Device D2" }).closest("tr")!;
  expect(within(d2).getByText("ACME FLEET")).toBeTruthy();
  expect(within(d2).getByText("ABC-1234")).toBeTruthy();
});

test("a device case shows what each file said in its newest month, and where to fix it", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "GET /api/v1/cases/1": { status: 200, body: DETAIL },
  });
  openAt("/cases/1");
  const drawer = await screen.findByRole("dialog", { name: "Device D2" });
  expect(within(drawer).getByText("ACME FLEET · ABC-1234")).toBeTruthy();
  expect(within(drawer).getByText("From the files of December 2026")).toBeTruthy();
  const invoice = within(drawer).getByRole("region", { name: "3DT invoice" });
  expect(within(invoice).getByText("27032")).toBeTruthy();
  const fix = within(drawer).getByRole("region", { name: "Where to fix it" });
  const advice = within(fix).getAllByRole("listitem").map((li) => li.textContent);
  expect(advice).toHaveLength(2);
  expect(advice[0]).toMatch(/no AX line carries this serial/);
  expect(advice[1]).toMatch(/inactive/);
});

test("a device with no unit listing row is advised to be checked in 3DT", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/cases/1": { status: 200, body: { ...DETAIL, device: { ...DETAIL.device, unit_status: null } } },
  });
  openAt("/cases/1", READER);
  const fix = await screen.findByRole("region", { name: "Where to fix it" });
  const advice = within(fix).getAllByRole("listitem").map((li) => li.textContent);
  expect(advice[1]).toMatch(/not in the unit listing/);
});

test("a device the newest month's run does not have says so", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/cases/1": { status: 200, body: { ...DETAIL, device: null } },
  });
  openAt("/cases/1", READER);
  const drawer = await screen.findByRole("dialog", { name: "Device D2" });
  expect(within(drawer).getByText("This device is not in the published run of December 2026.")).toBeTruthy();
  expect(within(drawer).queryByRole("region", { name: "Where to fix it" })).toBeNull();
});

test("a customer case is titled with the customer's name", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/cases/1": {
      status: 200,
      body: { ...DETAIL, subject_type: "customer", subject_key: "C1", subject_name: "ACME SA", unit_name: null, device: null },
    },
  });
  openAt("/cases/1", READER);
  expect(await screen.findByRole("dialog", { name: "Customer ACME SA (C1)" })).toBeTruthy();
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

test("a case whose month was removed waits for new data, in the list and in its drawer", async () => {
  const waiting = { periods: ["2026-11-01"], waiting: ["2026-11-01"] };
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: { items: [aCase(1, "D2", waiting)], next_cursor: null } },
    "GET /api/v1/cases/1": { status: 200, body: { ...DETAIL, ...waiting, seen_in_period: null, device: null,
      history: [{ period: "2026-11-01", run_id: null, outcome: "unexplained" }] } },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
  });
  openAt("/cases/1");
  expect(await screen.findByText("November 2026 (waiting for new data)")).toBeTruthy();
  expect(await screen.findByText("November 2026: Waiting for new data")).toBeTruthy();
  expect(screen.getByText(/The case is updated when the month is published again/)).toBeTruthy();
});

test("a case is found by part of its device ID, and only what is shown stays ticked", async () => {
  const api = fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "POST /api/v1/cases/bulk": { status: 200, body: { updated: 1 } },
  });
  openAt("/cases");
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select D2" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Select D3" }));
  fireEvent.change(screen.getByRole("searchbox", { name: "Device" }), { target: { value: "d 3" } });
  expect(screen.queryByRole("link", { name: "Device D2" })).toBeNull();
  expect(screen.getByRole("link", { name: "Device D3" })).toBeTruthy();
  const bar = screen.getByRole("group", { name: "1 selected" });
  fireEvent.change(within(bar).getByLabelText("Reason"), { target: { value: "other" } });
  fireEvent.click(within(bar).getByRole("button", { name: "Resolve" }));
  await waitFor(() => expect(api.calls.find((c) => c.path === "/api/v1/cases/bulk")?.body)
    .toEqual({ ids: [2], state: "resolved", resolution_code: "other" }));
});

test("a device with no case in this state can be looked for in all of them", async () => {
  const api = fakeApi({ "GET /api/v1/cases": { status: 200, body: LIST } });
  openAt("/cases", READER);
  await screen.findByRole("table");
  fireEvent.change(screen.getByRole("searchbox", { name: "Device" }), { target: { value: "999" } });
  expect(screen.getByText("No case for this device in this state.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Search all states" }));
  await waitFor(() => expect(api.calls.filter((c) => c.path === "/api/v1/cases")).toHaveLength(2));
  expect(api.calls.at(-1)!.query).not.toContain("state=");
  expect((screen.getByRole("searchbox", { name: "Device" }) as HTMLInputElement).value).toBe("999");
  expect(await screen.findByText("No case for this device.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Search all states" })).toBeNull();
});

test("cases sort inside each assignee's group, blanks last, and bulk changes go to the ticked ones", async () => {
  const api = fakeApi({
    "GET /api/v1/cases": { status: 200, body: { next_cursor: null, items: [
      aCase(1, "D9", { due_date: "2027-01-15" }),
      aCase(2, "D7"),
      aCase(3, "D8", { due_date: "2027-01-02" }),
      aCase(4, "D5", { assignee_id: 9, assignee_name: "Maria" }),
    ] } },
    "GET /api/v1/dashboards/grantees": { status: 200, body: GRANTEES },
    "POST /api/v1/cases/bulk": { status: 200, body: { updated: 1 } },
  });
  openAt("/cases");
  await screen.findByRole("table");
  const keys = () => screen.getAllByRole("link").map((a) => a.textContent);
  fireEvent.click(screen.getByRole("checkbox", { name: "Select D8" }));
  fireEvent.click(screen.getByRole("button", { name: "Subject" }));
  expect(keys()).toEqual(["Device D7", "Device D8", "Device D9", "Device D5"]);
  fireEvent.click(screen.getByRole("button", { name: "Due" }));
  expect(keys()).toEqual(["Device D8", "Device D9", "Device D7", "Device D5"]);
  fireEvent.click(screen.getByRole("button", { name: "Due" }));
  expect(keys()).toEqual(["Device D9", "Device D8", "Device D7", "Device D5"]);
  expect(screen.getByRole("columnheader", { name: "Due" }).getAttribute("aria-sort")).toBe("descending");
  fireEvent.click(screen.getByRole("button", { name: "Assign" }));
  await waitFor(() => expect(api.calls.find((c) => c.path === "/api/v1/cases/bulk")?.body).toEqual({ ids: [3], assignee_id: null }));
});

test("a device on lines AX does not charge is advised to have them checked", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/cases/1": { status: 200, body: { ...DETAIL, device: { ...DETAIL.device, unit_status: "Active", review_reason: "ax_line_not_charged" } } },
  });
  openAt("/cases/1", READER);
  const fix = await screen.findByRole("region", { name: "Where to fix it" });
  const advice = within(fix).getAllByRole("listitem").map((li) => li.textContent);
  expect(advice).toHaveLength(1);
  expect(advice[0]).toMatch(/why the line is not charged/);
});

test("a case closed because its device is inactive and not billed asks for nothing", async () => {
  fakeApi({
    "GET /api/v1/cases": { status: 200, body: LIST },
    "GET /api/v1/cases/1": { status: 200, body: {
      ...DETAIL, state: "resolved", resolution_code: "not_billable",
      device: { ...DETAIL.device, outcome: "inactive_not_billed", unexplained_group: null },
      history: [{ period: "2026-12-01", run_id: 7, outcome: "inactive_not_billed" }],
    } },
  });
  openAt("/cases/1", READER);
  const drawer = await screen.findByRole("dialog", { name: "Device D2" });
  expect(within(drawer).getByText("December 2026: Inactive, not billed")).toBeTruthy();
  expect(within(drawer).getByText(/No follow-up is needed/)).toBeTruthy();
  expect(within(drawer).queryByRole("region", { name: "Where to fix it" })).toBeNull();
});
