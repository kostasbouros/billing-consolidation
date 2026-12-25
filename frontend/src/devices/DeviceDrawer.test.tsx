import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { CategoriesProvider } from "../rules/categories";
import { DeviceDrawer } from "./DeviceDrawer";
import { device } from "./testing";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const D = device("DEV1", {
  outcome: "matched_id", on_ax: true, td_company: "Acme Transport", td_invoice_no: "INV-9", td_services: ["Fleet basic"],
  ax_billing_customer_name: "Acme SA", ax_vehicle: "ABC1234", ax_entities: ["41"], unit_status: "Active", last_data_days: 2,
});
const HISTORY = [
  { period: "2026-09", run_id: 3, outcome: "unexplained", customer_key: "C1", unit_status: "Active" },
  { period: "2026-11", run_id: 12, outcome: "matched_id", customer_key: "C1", unit_status: "Active" },
  { period: "2026-10", run_id: 8, outcome: "ax_only", customer_key: "C1", unit_status: null },
];

test("the 3DT side and the AX side sit in their own columns", async () => {
  fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY } });
  render(<DeviceDrawer device={D} onClose={() => {}} />);
  const td = screen.getByRole("region", { name: "3DT invoice" });
  const ax = screen.getByRole("region", { name: "AX" });
  expect(within(td).getByText("Acme Transport")).toBeTruthy();
  expect(within(td).getByText("INV-9")).toBeTruthy();
  expect(within(ax).getByText("Acme SA")).toBeTruthy();
  expect(within(ax).getByText("ABC1234")).toBeTruthy();
  expect(within(ax).queryByText("Acme Transport")).toBeNull();
  await screen.findByText("November 2026");
});

test("the drawer names the device's customer with its code", () => {
  fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY } });
  render(<DeviceDrawer device={{ ...D, customer_from_ax: true, customer_key: "C1", customer_name: "Acme SA" }} onClose={() => {}} />);
  expect(screen.getByText(/Customer: Acme SA \(C1\)/)).toBeTruthy();
});

test("the history lists months newest first", async () => {
  const api = fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY } });
  render(<DeviceDrawer device={D} onClose={() => {}} />);
  const table = await screen.findByRole("table", { name: "History" });
  const months = within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
  expect(months).toEqual(["November 2026", "October 2026", "September 2026"]);
  expect(api.calls[0]!.path).toBe("/api/v1/devices/DEV1/history");
});

test("a history that fails to load says so", async () => {
  fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 500 } });
  render(<DeviceDrawer device={D} onClose={() => {}} />);
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
});

test("a device with a live case links to it; without one, nothing is shown", async () => {
  const live = { id: 31, subject_type: "device", subject_key: "DEV1", state: "investigating", periods: ["2026-11-01"] };
  const api = fakeApi({
    "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY },
    "GET /api/v1/cases": { status: 200, body: { items: [{ ...live, id: 30, state: "resolved" }, live], next_cursor: null } },
  });
  render(<DeviceDrawer device={D} onClose={() => {}} />);
  const link = await screen.findByRole("link", { name: /Review case/ });
  expect(link.getAttribute("href")).toBe("#/cases/31");
  expect(link.textContent).toContain("Investigating");
  expect(api.calls.find((c) => c.path === "/api/v1/cases")?.query).toBe("?subject_type=device&subject_key=DEV1");
  cleanup();
  fakeApi({
    "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY },
    "GET /api/v1/cases": { status: 403 },
  });
  render(<DeviceDrawer device={D} onClose={() => {}} />);
  await screen.findByText("November 2026");
  expect(screen.queryByRole("link", { name: /Review case/ })).toBeNull();
});

test("the review reason is in words, and AX says when it has the device without charging it", () => {
  fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY } });
  render(<DeviceDrawer device={{ ...D, outcome: "unexplained", on_ax: false, review_reason: "ax_line_not_charged" }} onClose={() => {}} />);
  expect(screen.getByText("Review reason: AX has this serial only on lines it does not charge")).toBeTruthy();
  const ax = screen.getByRole("region", { name: "AX" });
  expect(within(ax).getByText("Only on lines that are not charged")).toBeTruthy();
});

test("an inactive device that AX does not bill says that nothing needs to be done", () => {
  fakeApi({ "GET /api/v1/devices/DEV1/history": { status: 200, body: HISTORY } });
  render(<DeviceDrawer device={{ ...D, outcome: "inactive_not_billed", on_ax: false, unit_status: "Inactive" }} onClose={() => {}} />);
  expect(screen.getByText(/^Inactive, not billed/)).toBeTruthy();
  expect(screen.getByText(/No follow-up is needed/)).toBeTruthy();
});

test("a matched device shows both its outcome and its own category", async () => {
  fakeApi({ "GET /api/v1/rule-categories": { status: 200, body: [{ key: "group", name_el: "Όμιλος", name_en: "Group", in_use: true }] } });
  render(<CategoriesProvider on><DeviceDrawer device={{ ...D, category: "group" }} onClose={() => {}} /></CategoriesProvider>);
  expect(await screen.findByText("Category: Group")).toBeTruthy();
  expect(screen.getByText(/^Matched by ID/)).toBeTruthy();
});
