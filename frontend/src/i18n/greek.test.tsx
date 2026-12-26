import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { initI18n } from "./index";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the sign-in screen in Greek shows Greek labels", async () => {
  fakeApi({ "GET /api/v1/auth/me": { status: 401 } });
  initI18n("el");
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Σύνδεση" })).toBeTruthy();
  expect(screen.getByLabelText("Κωδικός πρόσβασης")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Σύνδεση" })).toBeTruthy();
});

// Screen text in English that must not survive in a Greek render. Data the server sends (role
// names, setting descriptions, e-mails) is not screen text and stays as sent.
const ENGLISH = ["Sign in", "Sign out", "Password", "Users", "Roles", "Settings", "Audit log", "Save",
  "Cancel", "Loading", "Administration", "Dashboards", "Details", "Manage", "Add a user", "Older",
  "Deactivate", "Before", "After"];

/** Every visible word plus the accessible names, placeholders and option-group labels, which
 * textContent misses. */
function shownText(): string {
  const attributes = [...document.body.querySelectorAll("[aria-label],[placeholder],optgroup[label]")].flatMap((el) => [
    el.getAttribute("aria-label") ?? "", el.getAttribute("placeholder") ?? "", el.tagName === "OPTGROUP" ? el.getAttribute("label") ?? "" : "",
  ]);
  return [document.body.textContent ?? "", ...attributes].join("\n");
}

function expectNoEnglish() {
  const text = shownText();
  for (const word of ENGLISH) expect(text, `"${word}" is still in English`).not.toContain(word);
}

const ADMIN_DATA = {
  "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
  "GET /api/v1/auth/me": { status: 200, body: ME_ADMIN },
  "GET /api/v1/users": { status: 200, body: [
    { id: 7, email: "a@example.test", display_name: "Άννα", is_active: true, roles: ["analyst"] },
  ] },
  "GET /api/v1/roles": { status: 200, body: [{ code: "analyst", name: "Αναλυτής", permissions: ["x:y"] }] },
  "GET /api/v1/permissions": { status: 200, body: [{ code: "x:y", description: "Δοκιμή" }] },
  "GET /api/v1/settings": { status: 200, body: [
    { key: "session_ttl_minutes", description: "Διάρκεια", value: 60, minimum: 5, maximum: 600,
      decimals: 0, etag: '"1"' },
  ] },
  "GET /api/v1/ui-languages": { status: 200, body: { ai_enabled: true, languages: [
    { code: "el", built_in: true, enabled: true }, { code: "ro", built_in: false, enabled: false },
  ] } },
  "GET /api/v1/ui-languages/ro": { status: 200, body: { enabled: false, translating: false, error: null, texts: [] } },
  "GET /api/v1/ui-languages/el": { status: 200, body: { enabled: true, translating: false, error: null, texts: [] } },
  "GET /api/v1/audit-log": { status: 200, body: { items: [
    { id: 42, at: "2026-12-05T10:15:30Z", actor_id: 1, action: "user.update", entity: "user",
      entity_id: "7", before: null, after: null, ip: null, user_agent: null },
  ], next_cursor: "c" } },
};

test.each(["users", "roles", "settings", "translations", "audit"])("the %s page in Greek has no English screen text",
  async (page) => {
    window.history.replaceState(null, "", `/#/admin/${page}`);
    fakeApi(ADMIN_DATA);
    initI18n("el");
    render(<App />);
    await screen.findByRole("heading", { level: 2 });
    await waitFor(() => expect(screen.queryByText(/Φόρτωση/)).toBeNull());
    if (page === "users") {
      fireEvent.click(screen.getByRole("button", { name: "Διαχείριση: Άννα" }));
      fireEvent.click(screen.getByRole("button", { name: "Απενεργοποίηση" }));
    }
    if (page === "audit") fireEvent.click(screen.getByRole("button", { name: "Λεπτομέρειες της εγγραφής 42" }));
    if (page === "translations") {
      for (const lang of ["ro", "el"]) {
        fireEvent.change(screen.getByLabelText("Γλώσσα", { selector: ".translations select" }), { target: { value: lang } });
        await screen.findByRole("heading", { name: "Όλα τα κείμενα" });
        // The table lists the English originals, so only what stands around it is checked.
        document.querySelector(".translations .table-box")!.remove();
        expectNoEnglish();
      }
      return window.history.replaceState(null, "", "/");
    }
    expectNoEnglish();
    window.history.replaceState(null, "", "/");
  });

test("the sign-in steps in Greek have no English screen text", async () => {
  fakeApi({ "GET /api/v1/auth/me": { status: 401 } });
  initI18n("el");
  render(<App />);
  await screen.findByRole("heading", { name: "Σύνδεση" });
  expectNoEnglish();
  cleanup();

  for (const mfa of ["code_required", "enrolment_required"]) {
    fakeApi({ "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, mfa } } });
    render(<App />);
    await screen.findByRole("heading");
    expectNoEnglish();
    cleanup();
  }

  window.history.replaceState(null, "", "/set-password#token=abc");
  render(<App />);
  await screen.findByRole("heading");
  expectNoEnglish();
  window.history.replaceState(null, "", "/");
});

test("the imports screen in Greek has no English screen text", async () => {
  window.history.replaceState(null, "", "/#/imports?period=2026-11");
  fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, permissions: ["imports:read", "imports:create",
      "periods:read", "periods:create", "runs:read", "runs:create", "dashboards:read"] } },
    "GET /api/v1/dashboards": { status: 200, body: [] },
    "GET /api/v1/periods": { status: 200, body: [{ period: "2026-11", status: "open" }] },
    "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } },
    "GET /api/v1/imports": { status: 200, body: { items: [{
      id: 31, period: "2026-11", status: "needs_review", source_type: "ax", original_filename: "ax.xlsx", size_bytes: 1,
      sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null,
      row_count: 10, rejected_count: 0, uploaded_by: 1, uploaded_at: "2026-12-01T08:00:00Z", confirmed_by: null,
      confirmed_at: null, superseded_by: null }], next_cursor: null } },
  });
  initI18n("el");
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Εισαγωγές" });
  // Wait for every part: the strip's run line and the history's row.
  await screen.findByText("Δεν υπάρχει ακόμη εκτέλεση αυτού του μήνα");
  await screen.findByText("ax.xlsx");
  expect(screen.getByRole("button", { name: "Εκκίνηση εκτέλεσης" })).toBeTruthy();
  for (const word of ["Imports", "Month", "Drop", "Start run", "Ready", "Missing", "Review", "Issues", "Source", "Stage", "No run"]) {
    expect(shownText(), `"${word}" is still in English`).not.toContain(word);
  }
  window.history.replaceState(null, "", "/");
});

test("the dashboard screen in Greek has no English screen text, viewing, sharing or editing", async () => {
  window.history.replaceState(null, "", "/#/dashboards/7?period=2026-11&run=12");
  const at = (id: string, type: string, config: Record<string, unknown>, y: number) => ({ id, type, version: 1, config, x: 0, y, w: 6, h: 3 });
  const widgets = [
    at("k", "kpi_card", { kpi: "matched", filters: { region: "greece" } }, 0), at("b", "outcome_bar", {}, 3),
    at("t", "trend_12m", {}, 6), at("c", "top_customers_by_gap", { n: 10 }, 9), at("m", "unexplained_matrix", {}, 12),
    at("i", "import_status", {}, 15), at("d", "device_list", { limit: 20 }, 18), at("r", "old_thing", {}, 21),
    at("p", "connections_by_product", {}, 24), at("q", "connections_b2b", {}, 27),
  ];
  const opt = (e?: string[]) => ({ anyOf: [e ? { enum: e, type: "string" } : { type: "string" }, { type: "null" }] });
  fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, id: 3, permissions: ["runs:read", "dashboards:read",
      "dashboards:create", "dashboards:share"] } },
    "GET /api/v1/dashboards": { status: 200, body: [{ id: 7, name: "Ο πίνακάς μου", kind: "own", owner_id: 3, editable: true }] },
    "GET /api/v1/runs": { status: 200, body: { items: [{ id: 12, period: "2026-11", status: "published",
      published_at: "2026-12-05T08:00:00Z", ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [], created_at: "2026-12-01T08:00:00Z",
      started_at: null, finished_at: null, started_by: null, published_by: null, engine_version: "1", rule_set_id: null,
      integrity_ok: true, integrity_failures: null, totals: null }], next_cursor: null } },
    "GET /api/v1/dashboards/7": { status: 200, headers: { ETag: '"b7"' }, body: { id: 7, name: "Ο πίνακάς μου", kind: "own",
      owner_id: 3, editable: true, schema_version: 1, layout: { widgets } } },
    "GET /api/v1/dashboard-widgets": { status: 200, body: [{ name: "kpi_card", version: 1, dimensions: ["customer", "region"],
      config_schema: { type: "object", $defs: { Filters: { properties: { customer: opt(), region: opt(["greece", "international"]) } } },
        properties: { kpi: { enum: ["devices", "matched"], type: "string" }, filters: { $ref: "#/$defs/Filters" } } } }] },
    "GET /api/v1/dashboards/7/shares": { status: 200, body: [{ id: 1, grantee_user_id: null, grantee_role: "viewer", granted_at: "2026-12-20T10:00:00Z" }] },
    "GET /api/v1/dashboards/grantees": { status: 200, body: { users: [{ id: 2, display_name: "Μαρία Π" }], roles: [{ code: "viewer", name: "Θεατής" }] } },
    "POST /api/v1/runs/12/widget-data": { status: 200, body: { results: [
      { id: "k", status: "ok", data: { value: 105, previous: 100, percent: 62.13, previous_percent: 60.5 } },
      { id: "b", status: "ok", data: { segments: { matched_id: 97, matched_vehicle: 8, unexplained: 34 } } },
      { id: "t", status: "ok", data: { points: [{ period: "2026-10", matched: 90, td_only: 12 }, { period: "2026-11", matched: 105, td_only: 34 }] } },
      { id: "c", status: "ok", data: { customers: [{ customer_key: "542655552", name: "Πελάτης Α", td_devices: 44, ax_devices: 40, gap: 4 }] } },
      { id: "m", status: "ok", data: { rows: [{ unexplained_group: "company_in_ax", unit_status: "not_in_listing", devices: 5 }] } },
      { id: "i", status: "ok", data: { sources: [{ source_type: "ax", ready: 1, needs_review: 0, warnings: 2 }], finished_at: null, published_at: null } },
      { id: "d", status: "ok", data: { devices: [{ device_key: "ABC123", outcome: "unexplained", customer_key: "542655552", ax_billing_customer_name: null }] } },
      { id: "r", status: "retired", data: null },
      { id: "p", status: "ok", data: { products: [{ product: null, td: 3, ax: 1, subscriptions: 2, subscriptions_49: 1, subscriptions_41: 1 }],
        total: { product: null, td: 3, ax: 1, subscriptions: 2, subscriptions_49: 1, subscriptions_41: 1 } } },
      { id: "q", status: "ok", data: { months: [{ period: "2026-11", opening: null, new: null, disconnected: null, closing: 115, churn: null }],
        year: { new: null, disconnected: null, churn: null } } },
    ] } },
  });
  initI18n("el");
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Ο πίνακάς μου" });
  await screen.findByText("Πελάτης Α");
  const words = ["Edit", "Copy", "Share", "Delete", "Matched", "Unexplained", "Device", "Customer", "Region", "Greece",
    "Month", "Share", "Gap", "Total", "previous", "points", "Ready", "warning", "published", "Widget", "Group", "onnection", "ubscription", "Opening", "New", "Closing", "Churn", "Sheet"];
  const check = () => {
    for (const word of [...ENGLISH, ...words]) expect(shownText(), `"${word}" is still in English`).not.toContain(word);
  };
  check();
  fireEvent.click(screen.getByRole("button", { name: "Κοινοποίηση" }));
  await screen.findByText("Όλοι με τον ρόλο Θεατής");
  for (const word of ["People", "Shared with", "Stop sharing", "Close", "Everyone"]) {
    expect(shownText(), `"${word}" is still in English`).not.toContain(word);
  }
  check();
  fireEvent.click(screen.getByRole("button", { name: "Κλείσιμο" }));
  fireEvent.click(screen.getByRole("button", { name: "Επεξεργασία" }));
  fireEvent.click(await screen.findByRole("button", { name: "Ρυθμίσεις: Αντιστοιχισμένες" }));
  for (const word of ["Move", "wider", "narrower", "taller", "shorter", "Remove", "Arrange", "Any", "Apply", "KPI", "Add", "Resize"]) {
    expect(shownText(), `"${word}" is still in English`).not.toContain(word);
  }
  check();
  window.history.replaceState(null, "", "/");
});

test("the reconciliation, customers and devices screens in Greek have no English screen text", async () => {
  const run = { id: 12, period: "2026-11", status: "published", published_at: "2026-12-05T08:00:00Z", ax_batch_ids: [], td_batch_ids: [],
    unit_batch_id: null, unit_batch_ids: [], created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null, published_by: null,
    engine_version: "1", rule_set_id: null, integrity_ok: true, integrity_failures: null, totals: null };
  const dev = { device_key: "DEV1", outcome: "unexplained", on_invoice: true, on_ax: true, customer_key: "C1", customer_from_ax: false,
    td_services: ["S1"], ax_entities: ["41"], ax_products: ["P1"], probable_swap: true, td_region: "greece", td_company: "Εταιρεία Α",
    td_unit_name: null, td_invoice_no: null, ax_billing_customer_code: null, ax_billing_customer_name: null, ax_vehicle: null,
    review_reason: null, unexplained_group: null, unit_status: "Active", last_data_days: 3, product_info: null, unit_model: null,
    sim: null, created_date: null };
  const page = (items: unknown[]) => ({ status: 200, body: { items, next_cursor: null } });
  fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, id: 4, permissions: ["runs:read", "exports:create", "dashboards:read"] } },
    "GET /api/v1/dashboards": { status: 200, body: [] },
    "GET /api/v1/runs": { status: 200, body: { items: [run], next_cursor: null } },
    "GET /api/v1/runs/12/products": { status: 200, body: [{ product_info: "Π1", devices: 3, outcomes: { matched_id: 3 } }] },
    "GET /api/v1/runs/12/services": { status: 200, body: [{ service: "Υ1", devices: 3, outcomes: { matched_id: 3 } }] },
    "GET /api/v1/runs/12/unexplained": { status: 200, body: [{ unexplained_group: "company_in_ax", unit_status: "not_in_listing", devices: 2 }] },
    "GET /api/v1/runs/12/active-findings": page([{ device_key: "DEV1", finding: "not_invoiced_anywhere", company: null, unit_name: null, product_type: null }]),
    "GET /api/v1/runs/12/overdue": page([{ ax_line_id: 1, ax_entity: "41", agreement: "SA-1", line_no: "1", kind: "unknown_frequency", due: null }]),
    "GET /api/v1/runs/12/devices": page([dev]),
    "GET /api/v1/runs/12/customers": page([{ customer_key: "C1", customer_from_ax: false, customer_name: "C1", td_devices: 1, ax_devices: 0,
      outcomes: { unexplained: 1 }, gap: 1, flag: "3dt_bills_more" }]),
    "GET /api/v1/devices/DEV1/history": { status: 200, body: [{ period: "2026-11", run_id: 12, outcome: "unexplained", customer_key: "C1", unit_status: "Active" }] },
  });
  const sized = ["clientHeight", "clientWidth"].map((k) => [k, Object.getOwnPropertyDescriptor(HTMLElement.prototype, k)] as const);
  Object.defineProperty(HTMLElement.prototype, "clientHeight", { configurable: true, get: () => 800 });
  Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => 1200 });
  const words = ["Products", "Services", "Unexplained", "Active-units", "Overdue", "Probable", "Filter", "Export", "Region",
    "Devices", "Device", "Customer", "Flag", "Gap", "History", "Close", "No rows", "Clear filters", "bills more", "Open in",
    "Finding", "Kind", "Not invoiced", "Unknown", "Agreement", "Unit status", "Outcome", "Company", "loaded", "Month",
    "On the invoice", "In AX", "Billing", "Group", "Greece", "Active", "Yes", "No "];
  const check = (where: string) => {
    const text = shownText();
    for (const word of [...ENGLISH, ...words]) expect(text, `"${word}" is still in English on ${where}`).not.toContain(word);
  };
  initI18n("el");
  try {
    for (const tab of ["products", "services", "unexplained", "active-units", "overdue", "swaps"]) {
      window.history.replaceState(null, "", `/#/reconciliation/${tab}?period=2026-11&run=12`);
      render(<App />);
      await screen.findByRole("heading", { level: 1, name: "Συμφωνία" });
      await waitFor(() => expect(screen.queryByText(/Φόρτωση/)).toBeNull());
      await screen.findByRole("button", { name: "Εξαγωγή" });
      check(tab);
      cleanup();
    }
    window.history.replaceState(null, "", "/#/customers?period=2026-11&run=12");
    render(<App />);
    fireEvent.click(await screen.findByText("C1"));
    await screen.findByRole("table", { name: "Συσκευές του C1" });
    check("customers");
    cleanup();
    window.history.replaceState(null, "", "/#/devices?period=2026-11&run=12");
    render(<App />);
    fireEvent.click(await screen.findByText("DEV1"));
    await screen.findByRole("table", { name: "Ιστορικό" });
    check("devices");
  } finally {
    for (const [k, d] of sized) if (d) Object.defineProperty(HTMLElement.prototype, k, d);
    window.history.replaceState(null, "", "/");
  }
});

test("the trends screen in Greek has no English screen text", async () => {
  const kpis = (period: string, run_id: number | null, match_pct: number | null) => ({
    period, run_id, history_loaded: run_id === null, td_units: 10, ax_units: 9, matched: 8, td_only: 2, ax_only: 1,
    routes: 0, templates: 0, standby: 0, once: 0, name_matched: 0, ended_line_still_invoiced: 0, probable_swaps: 0,
    td_only_name_match: 0, ax_only_name_match: 0, td_only_silent_90d: 0, ax_vehicles_without_serial: 0,
    customers_ok: 0, customers_gap: 1, customers_routes: 0, match_pct });
  window.history.replaceState(null, "", "/#/trends?period=2026-11&run=12");
  fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, id: 4, permissions: ["runs:read", "dashboards:read"] } },
    "GET /api/v1/dashboards": { status: 200, body: [] },
    "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } },
    "GET /api/v1/trends": { status: 200, body: [kpis("2026-09", null, null), kpis("2026-10", 8, 60), kpis("2026-11", 12, 62.5)] },
    "GET /api/v1/runs/12/compare/8": { status: 200, body: {
      devices: [{ from_outcome: "absent", to_outcome: "unexplained", devices: 2 }],
      customers: [{ customer_key: "C2", customer_from_ax: false, from_gap: 0, to_gap: 2, change: 2 },
        { customer_key: "C3", customer_from_ax: true, from_gap: 2, to_gap: 0, change: -2 }] } },
    // The lists come from each run's customer rows: C2 newly unexplained, C3 resolved.
    "GET /api/v1/runs/8/customers": { status: 200, body: { items: [
      { customer_key: "C3", customer_from_ax: true, td_devices: 0, ax_devices: 2, outcomes: { unexplained: 2 }, gap: 2, flag: "3dt_bills_more" }],
      next_cursor: null } },
    "GET /api/v1/runs/12/customers": { status: 200, body: { items: [
      { customer_key: "C2", customer_from_ax: false, td_devices: 2, ax_devices: 0, outcomes: { unexplained: 2 }, gap: 2, flag: "3dt_bills_more" }],
      next_cursor: null } },
  });
  initI18n("el");
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Τάσεις" });
  await screen.findByRole("list", { name: "Επιλύθηκαν" });
  for (const word of [...ENGLISH, "Match", "only", "Matched", "Customers", "Source", "history", "Run ", "Compare", "From", "To",
    "New unexplained", "Resolved", "Before", "After", "Not in", "from AX", "from 3DT", "Month", "Devices", "Probable", "Ended"]) {
    expect(shownText(), `"${word}" is still in English`).not.toContain(word);
  }
  window.history.replaceState(null, "", "/");
});

test("the dashboard builder in Greek has no English screen text", async () => {
  window.history.replaceState(null, "", "/#/dashboards/7?period=2026-11&run=12");
  const all = ["customer", "company", "product", "service", "region", "business_line", "unit_status", "outcome"];
  fakeApi({
    "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
    "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, id: 3, permissions: ["runs:read", "dashboards:read", "dashboards:create"] } },
    "GET /api/v1/dashboards": { status: 200, body: [] },
    "GET /api/v1/runs": { status: 200, body: { items: [{ id: 12, period: "2026-11", status: "published",
      published_at: "2026-12-05T08:00:00Z", ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [], created_at: "2026-12-01T08:00:00Z",
      started_at: null, finished_at: null, started_by: null, published_by: null, engine_version: "1", rule_set_id: null,
      integrity_ok: true, integrity_failures: null, totals: null }], next_cursor: null } },
    "GET /api/v1/dashboards/7": { status: 200, headers: { ETag: '"b7"' }, body: { id: 7, name: "Ο πίνακάς μου", kind: "own",
      owner_id: 3, editable: true, schema_version: 1, layout: { widgets: [] } } },
    "GET /api/v1/dashboard-widgets": { status: 200, body: [] },
    "GET /api/v1/dashboard-measures": { status: 200, body: { enabled: true,
      measures: ["unexplained", "open_cases", "match_pct"].map((key) => ({ key, unit: "device", fixed_outcome: key === "unexplained" ? key : null,
        breakdowns: key === "unexplained" ? all.slice(0, 7) : [], filters: key === "unexplained" ? all.slice(0, 7) : [],
        charts: ["number"], better: null, as_of: "run", status: "active", replaced_by: null })),
      dimensions: all.map((key) => ({ key, several: false, can_be_blank: true, values: key === "region" ? ["greece"] : null })) } },
    "POST /api/v1/runs/12/filter-values": { status: 200, body: { values: [], more: true, blank: 2 } },
  });
  initI18n("el");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Επεξεργασία" }));
  const words = [...ENGLISH, "Widget", "Undo", "Redo", "Build", "Ready", "Unexplained", "Match", "What", "Split", "Filter", "Show",
    "Number", "Bars", "Table", "More", "Title", "Order", "Rows", "Any", "blank", "already", "cannot", "Close", "Nothing", "Search", "Duplicate"];
  const check = () => { for (const word of words) expect(shownText(), `"${word}" is still in English`).not.toContain(word); };
  fireEvent.click(await screen.findByRole("button", { name: "Προσθήκη γραφικού στοιχείου" }));
  check();
  fireEvent.click(screen.getByRole("button", { name: "Φτιάξτε το δικό σας" }));
  fireEvent.change(screen.getByLabelText("Ανάλυση ανά"), { target: { value: "product" } });
  fireEvent.click(screen.getByRole("button", { name: "Πελάτης: Οποιαδήποτε" }));
  await screen.findByText("Δεν βρέθηκε τίποτα");
  check();
  fireEvent.change(screen.getByLabelText("Τι μετράμε"), { target: { value: "open_cases" } });
  check();
  window.history.replaceState(null, "", "/");
});
