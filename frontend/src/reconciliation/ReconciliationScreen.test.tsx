import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { fakeApi, ME_ADMIN, type Reply } from "../testing/fakeApi";
import { DistributorsProvider } from "../imports/DistributorNames";
import { CategoriesProvider } from "../rules/categories";
import { ReconciliationScreen } from "./ReconciliationScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const MANAGER = { ...ME_ADMIN, id: 4, permissions: ["runs:read", "exports:create"] };
const VIEWER = { ...ME_ADMIN, id: 5, permissions: ["runs:read"] };
const page = (items: unknown[]) => ({ status: 200, body: { items, next_cursor: null } });

type Case = { tab: string; path: string; paged: boolean; row: unknown; shows: string };
const CASES: Case[] = [
  { tab: "products", path: "/api/v1/runs/12/products", paged: false,
    row: { product_info: "Tracker Pro", devices: 9, outcomes: { matched_id: 7, unexplained: 2 } }, shows: "Tracker Pro" },
  { tab: "services", path: "/api/v1/runs/12/services", paged: false,
    row: { service: "Fleet basic", devices: 4, outcomes: { matched_id: 4 } }, shows: "Fleet basic" },
  { tab: "unexplained", path: "/api/v1/runs/12/unexplained", paged: false,
    row: { unexplained_group: "company_in_ax", unit_status: "Active", devices: 3 }, shows: "Company in AX" },
  { tab: "active-units", path: "/api/v1/runs/12/active-findings", paged: true,
    row: { device_key: "DEV1", finding: "routes", company: "Acme", unit_name: "Van 1", product_type: null }, shows: "DEV1" },
  { tab: "overdue", path: "/api/v1/runs/12/overdue", paged: true,
    row: { ax_line_id: 1, ax_entity: "41", agreement: "SA-100", line_no: "2", kind: "overdue", due: "2026-10-01" }, shows: "SA-100" },
  { tab: "swaps", path: "/api/v1/runs/12/devices", paged: true,
    row: { device_key: "DEV9", outcome: "unexplained", customer_key: "C1", td_company: "Acme", probable_swap: true,
      on_invoice: true, on_ax: false, customer_from_ax: false, td_services: [], ax_entities: [], ax_products: [] }, shows: "DEV9" },
];

function open(tab: string, replies: Record<string, Reply>, me = MANAGER) {
  window.history.replaceState(null, "", `/#/reconciliation/${tab}?period=2026-11&run=12`);
  const api = fakeApi(replies);
  render(<ReconciliationScreen me={me} />);
  return api;
}

describe.each(CASES)("the $tab tab", ({ tab, path, paged, row, shows }) => {
  const reply = (items: unknown[]) => (paged ? page(items) : { status: 200, body: items });

  test("shows loading first", () => {
    open(tab, { [`GET ${path}`]: reply([row]) });
    expect(screen.getByText("Loading…")).toBeTruthy();
  });

  test("shows its rows", async () => {
    open(tab, { [`GET ${path}`]: reply([row]) });
    expect(await screen.findByText(shows)).toBeTruthy();
  });

  test("says when there are no rows", async () => {
    open(tab, { [`GET ${path}`]: reply([]) });
    expect(await screen.findByText("No rows")).toBeTruthy();
  });

  test("says when it could not load", async () => {
    open(tab, { [`GET ${path}`]: { status: 500 } });
    expect(await screen.findByText("Could not load this list")).toBeTruthy();
  });
});

test("the probable swaps tab asks only for probable swaps", async () => {
  const api = open("swaps", { "GET /api/v1/runs/12/devices": page([]) });
  await screen.findByText("No rows");
  expect(api.calls.find((c) => c.path === "/api/v1/runs/12/devices")!.query).toContain("probable_swap=true");
});

test("the paged tabs load every page", async () => {
  window.history.replaceState(null, "", "/#/reconciliation/overdue?period=2026-11&run=12");
  const asked: string[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    if (!url.pathname.endsWith("/overdue")) return new Response(null, { status: 404 }); // the summary panel
    asked.push(url.search);
    const second = url.searchParams.get("cursor") === "p2";
    const items = [{ ax_line_id: second ? 2 : 1, ax_entity: "41", agreement: second ? "SA-2" : "SA-1", line_no: "1", kind: "overdue", due: null }];
    return new Response(JSON.stringify({ items, next_cursor: second ? null : "p2" }), { status: 200, headers: { "content-type": "application/json" } });
  });
  render(<ReconciliationScreen me={MANAGER} />);
  expect(await screen.findByText("SA-2")).toBeTruthy();
  expect(screen.getByText("SA-1")).toBeTruthy();
  expect(asked).toHaveLength(2);
});

test("the finding filter goes to the server", async () => {
  const api = open("active-units", { "GET /api/v1/runs/12/active-findings": page([]) });
  await screen.findByText("No rows");
  fireEvent.change(screen.getByLabelText("Finding"), { target: { value: "routes" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("finding=routes"));
});

test("the overdue kind filter goes to the server", async () => {
  const api = open("overdue", { "GET /api/v1/runs/12/overdue": page([]) });
  await screen.findByText("No rows");
  fireEvent.change(screen.getByLabelText("Kind"), { target: { value: "unknown_frequency" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("kind=unknown_frequency"));
});

test("the text filter keeps matching rows", async () => {
  open("products", { "GET /api/v1/runs/12/products": { status: 200, body: [
    { product_info: "Tracker Pro", devices: 9, outcomes: {} }, { product_info: "Camera", devices: 1, outcomes: {} },
  ] } });
  await screen.findByText("Camera");
  fireEvent.change(screen.getByLabelText("Filter"), { target: { value: "track" } });
  expect(screen.queryByText("Camera")).toBeNull();
  expect(screen.getByText("Tracker Pro")).toBeTruthy();
});

test("the tab picks its export", async () => {
  const api = open("overdue", { "GET /api/v1/runs/12/overdue": page([]), "POST /api/v1/runs/12/exports": { status: 202, body: { export_id: 3 } } });
  await screen.findByText("No rows");
  fireEvent.click(screen.getByRole("button", { name: "Export" }));
  await waitFor(() => expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ format: "csv", view: "overdue", region: "greece" }));
});

test("the export is hidden without exports:create", async () => {
  open("products", { "GET /api/v1/runs/12/products": { status: 200, body: [] } }, VIEWER);
  await screen.findByText("No rows");
  expect(screen.queryByRole("button", { name: "Export" })).toBeNull();
});

test("no run for the month says so", () => {
  window.history.replaceState(null, "", "/#/reconciliation/products?period=2026-11");
  fakeApi();
  render(<ReconciliationScreen me={MANAGER} />);
  expect(screen.getByText("No published run for this month")).toBeTruthy();
});

test("a run without results says so", async () => {
  open("products", { "GET /api/v1/runs/12/products": { status: 409 } });
  expect(await screen.findByText("This month's run has no results")).toBeTruthy();
});

test("the tabs are links that keep the month", () => {
  open("products", { "GET /api/v1/runs/12/products": { status: 200, body: [] } });
  const link = screen.getByRole("link", { name: "Overdue billing" });
  expect(link.getAttribute("href")).toBe("#/reconciliation/overdue?period=2026-11&run=12");
  expect(screen.getByRole("link", { name: "Products" }).getAttribute("aria-current")).toBe("page");
});

test("an unknown tab opens Products", async () => {
  open("nonsense", { "GET /api/v1/runs/12/products": { status: 200, body: [] } });
  expect(screen.getByRole("link", { name: "Products" }).getAttribute("aria-current")).toBe("page");
});

test("an active unit in an own category names it", async () => {
  fakeApi({
    "GET /api/v1/rule-categories": { status: 200, body: [{ key: "group", name_el: "Όμιλος", name_en: "Group", in_use: true }] },
    "GET /api/v1/runs/12/active-findings": page([{ device_key: "DEV1", finding: "own_category", company: "Acme", unit_name: null, product_type: null, category: "group" }]),
  });
  window.history.replaceState(null, "", "/#/reconciliation/active-units?period=2026-11&run=12");
  render(<CategoriesProvider on><ReconciliationScreen me={MANAGER} /></CategoriesProvider>);
  expect(await screen.findByText("Own category: Group")).toBeTruthy();
});

test("an active unit not billed shows its distributor", async () => {
  window.history.replaceState(null, "", "/#/reconciliation/active-units?period=2026-11&run=12");
  fakeApi({
    "GET /api/v1/distributors": { status: 200, body: [{ id: 2, name: "Kenya", region: null, removed: false }] },
    "GET /api/v1/runs/12/active-findings": page([{ device_key: "DEV1", finding: "not_invoiced_anywhere", company: "Acme", unit_name: null, product_type: null, category: null, distributor_id: 2 }]),
  });
  render(<DistributorsProvider on><ReconciliationScreen me={MANAGER} /></DistributorsProvider>);
  expect(await screen.findByRole("columnheader", { name: "Distributor" })).toBeTruthy();
  expect(screen.getByText("Kenya")).toBeTruthy();
});
