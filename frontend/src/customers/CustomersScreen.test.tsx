import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { device } from "../devices/testing";
import { DistributorsProvider } from "../imports/DistributorNames";
import { ME_ADMIN } from "../testing/fakeApi";
import { CustomersScreen } from "./CustomersScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const MANAGER = { ...ME_ADMIN, id: 4, permissions: ["runs:read", "exports:create"] };
const VIEWER = { ...ME_ADMIN, id: 5, permissions: ["runs:read"] };
const customer = (key: string, fromAx: boolean, outcomes: Record<string, number>, more: object = {}) => ({
  customer_key: key, customer_from_ax: fromAx, customer_name: key, td_devices: 0, ax_devices: 0, outcomes, gap: 0, flag: "ok", distributors: [], ...more,
});
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

/** C1 is listed twice: once from AX (2 devices), once from the invoice side (1 device, and one
 * inactive and not billed, which no figure counts). */
const ROWS = [
  customer("C1", true, { matched_id: 1, ax_only: 1 }, { customer_name: "ACME SA", ax_devices: 2, flag: "ax_bills_more", gap: -1 }),
  customer("C1", false, { unexplained: 1 }, { td_devices: 1, flag: "3dt_bills_more", gap: 1 }),
  customer("C9", false, { matched_id: 3 }, { td_devices: 3, ax_devices: 3 }),
];
const C1_DEVICES = [
  device("A1", { customer_from_ax: true, outcome: "matched_id", customer_name: "ACME SA" }),
  device("A2", { customer_from_ax: true, outcome: "ax_only", customer_name: "ACME SA" }),
  device("T1", { customer_from_ax: false, outcome: "unexplained" }),
  device("T2", { customer_from_ax: false, outcome: "inactive_not_billed" }),
];

function customersApi(opts: { customers?: (q: URLSearchParams) => Response } = {}) {
  const asked: URL[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    asked.push(url);
    if (url.pathname === "/api/v1/runs/12/customers") return opts.customers?.(url.searchParams) ?? json({ items: ROWS, next_cursor: null });
    if (url.pathname === "/api/v1/runs/12/devices") {
      // Two pages for C1, so the drawer must follow the cursor.
      const second = url.searchParams.get("cursor") === "d2";
      const items = url.searchParams.get("customer") === "C1" ? (second ? C1_DEVICES.slice(2) : C1_DEVICES.slice(0, 2)) : [];
      return json({ items, next_cursor: second || url.searchParams.get("customer") !== "C1" ? null : "d2" });
    }
    return json(null, 404);
  });
  return asked;
}

function openAt(hash: string, me = MANAGER) {
  window.history.replaceState(null, "", `/#${hash}`);
  render(<CustomersScreen me={me} />);
}

const rowsOf = (table: HTMLElement) => within(table).getAllByRole("row").slice(1);

test("the roll-up lists each customer row", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  const table = screen.getByRole("table", { name: "Customers" });
  expect(rowsOf(table)).toHaveLength(3);
  expect(within(table).getByText("AX bills more")).toBeTruthy();
});

test("an AX customer shows its name, with the billing code in its own column", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  const table = screen.getByRole("table", { name: "Customers" });
  const header = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  expect(header.slice(0, 2)).toEqual(["Customer", "AX code"]);
  const [ax, td] = rowsOf(table).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
  expect(ax!.slice(0, 2)).toEqual(["ACME SA", "C1"]);
  expect(td!.slice(0, 2)).toEqual(["C1", ""]);
});

test("the flag filter goes to the server", async () => {
  const asked = customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.change(screen.getByLabelText("Flag"), { target: { value: "ax_bills_more" } });
  await waitFor(() => expect(asked.at(-1)!.searchParams.get("flag")).toBe("ax_bills_more"));
});

test.each([
  [0, "ACME SA (C1)", ["A1", "A2"]],
  [1, "C1", ["T1"]],
])("row %i's drawer lists only its own side's devices, as many as the row counts", async (index, title, keys) => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  const row = rowsOf(screen.getByRole("table", { name: "Customers" }))[index]!;
  fireEvent.click(within(row).getAllByRole("cell")[0]!);
  const drawer = screen.getByRole("dialog", { name: `Customer ${title}` });
  const list = await within(drawer).findByRole("table", { name: `Devices of ${title}` });
  const shown = rowsOf(list).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
  expect(shown).toEqual(keys);
  const counted = Object.values(ROWS[index]!.outcomes).reduce((a, b) => a + b, 0);
  expect(shown).toHaveLength(counted);
  expect(within(drawer).getByText(`${counted} device${counted === 1 ? "" : "s"}`)).toBeTruthy();
});

test.each([
  [0, "ACME SA"],
  [1, "C1"],
])("row %i's devices name their customer, not just its code", async (index, name) => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.click(within(rowsOf(screen.getByRole("table", { name: "Customers" }))[index]!).getAllByRole("cell")[0]!);
  const list = await screen.findByRole("table", { name: /^Devices of/ });
  const header = within(list).getAllByRole("columnheader").map((h) => h.textContent);
  const at = header.indexOf("Customer");
  const shown = rowsOf(list).map((r) => within(r).getAllByRole("cell")[at]!.textContent);
  expect(new Set(shown)).toEqual(new Set([name]));
});

test("the drawer links to Devices filtered to the customer", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.click(screen.getByText("C9"));
  const link = screen.getByRole("link", { name: "Open in Devices" });
  expect(link.getAttribute("href")).toBe("#/devices?period=2026-11&run=12&customer=C9");
});

test("Esc closes the drawer", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.click(screen.getByText("C9"));
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("loading, empty and error states", async () => {
  customersApi({ customers: () => json({ items: [], next_cursor: null }) });
  openAt("/customers?period=2026-11&run=12");
  expect(screen.getByText("Loading…")).toBeTruthy();
  expect(await screen.findByText("No rows")).toBeTruthy();
  cleanup();
  customersApi({ customers: () => json(null, 500) });
  openAt("/customers?period=2026-11&run=12");
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
});

test("no run, and a run without results", async () => {
  customersApi({ customers: () => json(null, 409) });
  openAt("/customers?period=2026-11");
  expect(screen.getByText("No published run for this month")).toBeTruthy();
  cleanup();
  openAt("/customers?period=2026-11&run=12");
  expect(await screen.findByText("This month's run has no results")).toBeTruthy();
});

test("export is the customers csv, hidden without exports:create", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12", VIEWER);
  await screen.findByText("C9");
  expect(screen.queryByRole("button", { name: "Export" })).toBeNull();
});

test("picking another month closes the drawer of the month before", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.click(screen.getByText("C9"));
  expect(screen.getByRole("dialog")).toBeTruthy();
  act(() => {
    window.history.replaceState(null, "", "/#/customers?period=2026-12&run=13");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("the largest gap comes first, whichever side bills more; a header takes over", async () => {
  const list = [customer("A", false, {}, { gap: 0 }), customer("B", false, {}, { gap: 2 }), customer("C", true, {}, { gap: -5 })];
  customersApi({ customers: () => json({ items: list, next_cursor: null }) });
  openAt("/customers?period=2026-11&run=12");
  const names = () => rowsOf(screen.getByRole("table", { name: "Customers" })).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
  await screen.findByText("A");
  expect(names()).toEqual(["C", "B", "A"]);
  fireEvent.click(screen.getByRole("button", { name: "Customer" }));
  expect(names()).toEqual(["A", "B", "C"]);
});

test("the customers-with-a-gap card opens the list on that filter, with its download", async () => {
  const asked = customersApi();
  openAt("/customers?period=2026-11&run=12&list=customers_gap", { ...VIEWER, permissions: ["runs:read", "lists:export"] });
  expect(await screen.findByRole("button", { name: "Download Excel" })).toBeTruthy();
  expect(asked[0]!.searchParams.get("flag")).toBe("with_gap");
  fireEvent.change(screen.getByLabelText("Flag"), { target: { value: "ok" } });
  await waitFor(() => expect(screen.queryByRole("button", { name: "Download Excel" })).toBeNull());
});

test("the drawer's devices can be searched by device ID", async () => {
  customersApi();
  openAt("/customers?period=2026-11&run=12");
  await screen.findByText("C9");
  fireEvent.click(within(rowsOf(screen.getByRole("table", { name: "Customers" }))[0]!).getAllByRole("cell")[0]!);
  const drawer = screen.getByRole("dialog", { name: "Customer ACME SA (C1)" });
  const list = () => within(drawer).getByRole("table", { name: "Devices of ACME SA (C1)" });
  const box = await within(drawer).findByRole("searchbox", { name: "Device" });
  fireEvent.change(box, { target: { value: "a 2" } });
  expect(rowsOf(list()).map((r) => within(r).getAllByRole("cell")[0]!.textContent)).toEqual(["A2"]);
  fireEvent.change(box, { target: { value: "nothing" } });
  expect(within(drawer).queryByRole("table")).toBeNull();
  expect(within(drawer).getByText("No rows")).toBeTruthy();
});

test("a customer's devices in own categories are counted, and its flag says so", async () => {
  customersApi({ customers: () => json({ items: [customer("C1", true, { matched_id: 1, own_category: 10 }, { flag: "own_category" })], next_cursor: null }) });
  openAt("/customers?period=2026-11&run=12");
  const row = await screen.findByRole("row", { name: /^C1/ });
  const at = screen.getAllByRole("columnheader").findIndex((h) => h.textContent === "Own category");
  expect(within(row).getAllByRole("cell")[at]!.textContent).toBe("10");
  expect(within(row).getAllByText("Own category")).toHaveLength(1);
});

test("a customer shows its distributors and can be filtered by one or by none", async () => {
  customersApi({ customers: () => json({ items: [
    customer("C1", true, {}, { distributors: [2, 1] }), customer("C2", false, {}, { distributors: [1] }), customer("C3", false, {}),
  ], next_cursor: null }) });
  const answer = globalThis.fetch;
  vi.stubGlobal("fetch", async (input: Request) => (new URL(input.url).pathname === "/api/v1/distributors"
    ? json([{ id: 1, name: "Kenya", region: null, removed: false }, { id: 2, name: "Brinks", region: null, removed: true }]) : answer(input)));
  window.history.replaceState(null, "", "/#/customers?period=2026-11&run=12");
  render(<DistributorsProvider on><CustomersScreen me={MANAGER} /></DistributorsProvider>);
  const pick = await screen.findByLabelText("Distributor");
  const names = () => rowsOf(screen.getByRole("table")).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent)).map((c) => [c[0], c[3]]);
  await waitFor(() => expect(names()).toEqual([["C1", "Brinks (removed), Kenya"], ["C2", "Kenya"], ["C3", "No distributor"]]));
  expect(within(pick).getAllByRole("option").map((o) => o.textContent)).toEqual(["All", "Kenya", "Brinks (removed)", "No distributor"]);
  fireEvent.change(pick, { target: { value: "1" } });
  expect(names().map(([key]) => key)).toEqual(["C1", "C2"]);
  fireEvent.change(pick, { target: { value: "none" } });
  expect(names().map(([key]) => key)).toEqual(["C3"]);
});
