import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { DistributorsProvider } from "../imports/DistributorNames";
import { RulesScreen } from "./RulesScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const MANAGER = { ...ME_ADMIN, id: 4, permissions: ["rules:read", "rules:edit", "mappings:read", "mappings:edit"] };
const ANALYST = { ...ME_ADMIN, id: 5, permissions: ["rules:read", "mappings:read", "mappings:edit"] };
const RULES = {
  version: 3, note: "x", created_by: 1, created_at: "2026-12-20T10:00:00Z", categories: [],
  rules: [{ category: "routes", own_category: null, applies_to: "all", conditions: [{ field: "3dt_company", op: "pattern", value: "^ROUTE" }], valid_from: null, valid_to: null, note: null }],
};
const VERSIONS = [
  { version: 3, note: "x", created_by: 1, created_at: "2026-12-20T10:00:00Z" },
  { version: 2, note: "y", created_by: 1, created_at: "2026-12-19T10:00:00Z" },
];
const KPI = { td_only: 34, matched: 97, name_matched: 8, routes: 6, templates: 3, standby: 6, once: 2, ax_only: 12, match_pct: 62.1 };
const PREVIEW = {
  run_id: 12,
  moves: [{ from_outcome: "unexplained", to_outcome: "routes", devices: 2 }],
  devices: [
    { device_key: "D1", from_outcome: "unexplained", to_outcome: "routes" },
    { device_key: "D2", from_outcome: "unexplained", to_outcome: "routes" },
  ],
  kpis_before: KPI,
  kpis_after: { ...KPI, td_only: 32, routes: 8 },
  categories: [],
};

function openAt(hash: string, me = MANAGER) {
  window.history.replaceState(null, "", `/#${hash}`);
  render(<RulesScreen me={me} />);
}

function rulesApi(more: Record<string, { status: number; body?: unknown }> = {}) {
  return fakeApi({
    "GET /api/v1/rules": { status: 200, body: RULES },
    "GET /api/v1/rules/versions": { status: 200, body: VERSIONS },
    "POST /api/v1/rules/preview": { status: 200, body: PREVIEW },
    "POST /api/v1/rules": { status: 201, body: { version: 4 } },
    ...more,
  });
}

test("save stays off until the draft as it is now has been previewed", async () => {
  const api = rulesApi();
  openAt("/rules?period=2026-11");
  fireEvent.click(await screen.findByRole("button", { name: "Add rule" }));
  fireEvent.change(screen.getByLabelText("Value of condition 1 of rule 2"), { target: { value: "^NEW" } });
  fireEvent.change(screen.getByLabelText("What changed"), { target: { value: "New routes customer" } });
  const save = screen.getByRole("button", { name: "Save as new version" });
  expect(save).toHaveProperty("disabled", true);

  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  const result = await screen.findByRole("region", { name: "Preview" });
  expect(within(result).getByRole("table", { name: "Devices that would move" }).textContent).toContain("Unexplained");
  const unexplained = within(within(result).getByRole("table", { name: "Headline numbers" })).getByRole("row", { name: /Unexplained/ });
  expect(within(unexplained).getAllByRole("cell").map((c) => c.textContent)).toEqual(["34", "32"]);
  expect(save).toHaveProperty("disabled", false);
  const sent = api.calls.find((c) => c.path === "/api/v1/rules/preview")?.body as { period: string; rules: unknown[] };
  expect(sent.period).toBe("2026-11");
  expect(sent.rules).toHaveLength(2);

  // Changing the draft after the preview turns save off again.
  fireEvent.change(screen.getByLabelText("Value of condition 1 of rule 2"), { target: { value: "^NEWER" } });
  expect(save).toHaveProperty("disabled", true);
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  await waitFor(() => expect(save).toHaveProperty("disabled", false));
  fireEvent.click(save);
  await screen.findByText("Saved as version 4. The next run uses it.");
  const saved = api.calls.find((c) => c.method === "POST" && c.path === "/api/v1/rules")?.body;
  expect(saved).toMatchObject({ base_version: 3, note: "New routes customer" });
});

test("a stale save says to reload", async () => {
  rulesApi({ "POST /api/v1/rules": { status: 409, body: { title: "x" } } });
  openAt("/rules?period=2026-11");
  fireEvent.change(await screen.findByLabelText("What changed"), { target: { value: "n" } });
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  await screen.findByRole("region", { name: "Preview" });
  fireEvent.click(screen.getByRole("button", { name: "Save as new version" }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/newer version/);
});

test("without rules:edit the rules are read-only", async () => {
  rulesApi();
  openAt("/rules", ANALYST);
  await screen.findByText("^ROUTE");
  expect(screen.queryByRole("button", { name: "Preview" })).toBeNull();
  expect(screen.queryByRole("textbox")).toBeNull();
});

const RUNS = [{ id: 12, period: "2026-11", status: "published", integrity_ok: true }];
const previewed = (api: ReturnType<typeof fakeApi>) =>
  (api.calls.find((c) => c.path === "/api/v1/rules/preview")?.body as { rules: { category: string; conditions: unknown[] }[] }).rules;

test("the preview sends the field, comparison and value picked", async () => {
  const api = rulesApi();
  openAt("/rules?period=2026-11");
  fireEvent.click(await screen.findByRole("button", { name: "Add rule" }));
  fireEvent.change(screen.getByLabelText("Category of rule 2"), { target: { value: "once" } });
  fireEvent.change(screen.getByLabelText("Field of condition 1 of rule 2"), { target: { value: "customer" } });
  fireEvent.change(screen.getByLabelText("Comparison of condition 1 of rule 2"), { target: { value: "is" } });
  fireEvent.change(screen.getByLabelText("Value of condition 1 of rule 2"), { target: { value: "G4S Kenya Limited" } });
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  await screen.findByRole("region", { name: "Preview" });
  expect(previewed(api)[1]).toMatchObject({
    category: "once", conditions: [{ field: "customer", op: "is", value: "G4S Kenya Limited" }],
  });
  // The rule from before is sent as it came.
  expect(previewed(api)[0]).toEqual(RULES.rules[0]);
});

test("a second condition can be added and removed, but not the only one", async () => {
  rulesApi();
  openAt("/rules");
  await screen.findByLabelText("Value of condition 1 of rule 1");
  expect(screen.queryByRole("button", { name: "Remove condition 1 of rule 1" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Add condition to rule 1" }));
  fireEvent.change(screen.getByLabelText("Value of condition 2 of rule 1"), { target: { value: "second" } });
  fireEvent.click(screen.getByRole("button", { name: "Remove condition 1 of rule 1" }));
  expect((screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement).value).toBe("second");
  expect(screen.queryByLabelText("Value of condition 2 of rule 1")).toBeNull();
});

test("the months and the note are folded behind a summary that says what they hold", async () => {
  rulesApi();
  openAt("/rules");
  const from = await screen.findByLabelText("From month of rule 1");
  const folded = from.closest("details")!;
  expect(folded.open).toBe(false);
  expect(folded.querySelector("summary")!.textContent).toBe("Every month");
  fireEvent.change(from, { target: { value: "2026-12" } });
  fireEvent.change(screen.getByLabelText("Note of rule 1"), { target: { value: "new contract" } });
  expect(folded.querySelector("summary")!.textContent).toBe("From December 2026 · new contract");
  fireEvent.change(screen.getByLabelText("To month of rule 1"), { target: { value: "2027-01" } });
  expect(folded.querySelector("summary")!.textContent).toBe("From December 2026 To January 2027 · new contract");
});

const options = (label: string) => [...(screen.getByLabelText(label) as HTMLSelectElement).options].map((o) => o.value);

test("a pattern is offered for the 3DT company only", async () => {
  rulesApi();
  openAt("/rules");
  const field = await screen.findByLabelText("Field of condition 1 of rule 1");
  expect(options("Comparison of condition 1 of rule 1")).toContain("pattern");
  fireEvent.change(field, { target: { value: "customer" } });
  expect((screen.getByLabelText("Comparison of condition 1 of rule 1") as HTMLSelectElement).value).toBe("is");
  expect(options("Comparison of condition 1 of rule 1")).toEqual(["is", "contains", "starts_with"]);
});

test("AX product is not offered: these categories only reach devices that AX does not bill", async () => {
  rulesApi();
  openAt("/rules");
  await screen.findByLabelText("Field of condition 1 of rule 1");
  expect(options("Field of condition 1 of rule 1")).toEqual([
    "3dt_company", "customer", "product", "service", "unit_group", "tags", "unit_status", "distributor_region", "serial", "3dt_serial"]);
});

test("a disregarded company is one exact 3DT company", async () => {
  const api = rulesApi();
  openAt("/rules?period=2026-11");
  fireEvent.click(await screen.findByRole("button", { name: "Add condition to rule 1" }));
  fireEvent.change(screen.getByLabelText("Category of rule 1"), { target: { value: "disregard" } });
  expect(options("Field of condition 1 of rule 1")).toEqual(["3dt_company"]);
  expect(options("Comparison of condition 1 of rule 1")).toEqual(["is"]);
  expect(screen.getByText("The exact name: accents and spaces must match.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Add condition to rule 1" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  await screen.findByRole("region", { name: "Preview" });
  expect(previewed(api)[0]!.conditions).toEqual([{ field: "3dt_company", op: "is", value: "^ROUTE" }]);
});

test("the value box suggests the customers of the preview month, by name", async () => {
  const api = rulesApi({
    "GET /api/v1/runs": { status: 200, body: { items: RUNS, next_cursor: null } },
    "POST /api/v1/runs/12/filter-values": { status: 200, body: {
      values: [{ key: "C1", label: "G4S Kenya Limited", devices: 90 }], more: false, blank: 0 } },
  });
  openAt("/rules?period=2026-11");
  fireEvent.change(await screen.findByLabelText("Field of condition 1 of rule 1"), { target: { value: "customer" } });
  const value = screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement;
  fireEvent.focus(value);
  fireEvent.change(value, { target: { value: "kenya" } });
  await waitFor(() => expect([...(value.list?.options ?? [])].map((o) => o.value)).toEqual(["G4S Kenya Limited"]));
  expect(api.calls.filter((c) => c.path.endsWith("/filter-values")).at(-1)?.body).toEqual({ dimension: "customer", search: "kenya" });
});

test("the value box suggests the regions of the distributors, each once, without a published run", async () => {
  const api = rulesApi({
    "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } },
    "GET /api/v1/distributors": { status: 200, body: [
      { id: 1, name: "A", region: "Cyprus", removed: false }, { id: 2, name: "B", region: "Cyprus", removed: false },
      { id: 3, name: "C", region: null, removed: false }, { id: 4, name: "D", region: "Africa", removed: true }] },
  });
  window.history.replaceState(null, "", "/#/rules?period=2026-11");
  render(<DistributorsProvider on><RulesScreen me={MANAGER} /></DistributorsProvider>);
  fireEvent.change(await screen.findByLabelText("Field of condition 1 of rule 1"), { target: { value: "distributor_region" } });
  const value = screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement;
  fireEvent.focus(value);
  await waitFor(() => expect([...(value.list?.options ?? [])].map((o) => o.value)).toEqual(["Africa", "Cyprus"]));
  expect(api.calls.some((c) => c.path.endsWith("/filter-values"))).toBe(false);
});

test("without a published run the value can still be typed", async () => {
  const api = rulesApi({ "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } } });
  openAt("/rules?period=2026-11");
  const value = await screen.findByLabelText("Value of condition 1 of rule 1") as HTMLInputElement;
  fireEvent.focus(value);
  fireEvent.change(value, { target: { value: "x" } });
  expect(value.value).toBe("x");
  expect(api.calls.some((c) => c.path.endsWith("/filter-values"))).toBe(false);
});

const QUEUE = {
  items: [
    { company: "Acme Ltd", devices: 2, suggestions: [
      { ax_billing_code: "C2", name: "ACME LIMITED", shared_vehicles: 1, similarity: 0.8 },
      { ax_billing_code: "C4", name: "ACME LTD", shared_vehicles: 0, similarity: 1 },
    ] },
    { company: "Beta", devices: 1, suggestions: [] },
  ],
  next_cursor: null,
};
const CONFIRMED = {
  items: [{ company: "Gamma", ax_billing_code: "C1", customer_name: "GAMMA SA", confirmed_by: 4, confirmed_by_name: "Kostas" }],
  next_cursor: null,
};

test("mappings: confirm the picked suggestion and clear a confirmed one", async () => {
  const api = fakeApi({
    "GET /api/v1/customer-aliases/unmapped": { status: 200, body: QUEUE },
    "GET /api/v1/customer-aliases": { status: 200, body: CONFIRMED },
    "POST /api/v1/customer-aliases/bulk": { status: 200, body: { confirmed: 1, cleared: 0 } },
  });
  openAt("/rules/mappings", ANALYST);
  const acme = await screen.findByLabelText("AX customer for Acme Ltd");
  expect((acme as HTMLSelectElement).value).toBe("C2"); // the best-ranked suggestion
  expect(screen.getByRole("checkbox", { name: "Select Beta" })).toHaveProperty("disabled", true);
  fireEvent.change(acme, { target: { value: "C4" } });
  fireEvent.click(screen.getByRole("checkbox", { name: "Select Acme Ltd" }));
  fireEvent.click(screen.getByRole("button", { name: "Confirm selected (1)" }));
  await waitFor(() => expect(api.calls.filter((c) => c.method === "POST")).toHaveLength(1));
  expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ items: [{ company: "Acme Ltd", ax_billing_code: "C4" }] });

  fireEvent.click(await screen.findByRole("button", { name: "Clear the mapping of Gamma" }));
  await waitFor(() => expect(api.calls.filter((c) => c.method === "POST")).toHaveLength(2));
  expect(api.calls.filter((c) => c.method === "POST")[1]?.body).toEqual({ items: [{ company: "Gamma", ax_billing_code: null }] });
});

test("the tabs show only the pages the user may read", async () => {
  fakeApi({
    "GET /api/v1/customer-aliases/unmapped": { status: 200, body: QUEUE },
    "GET /api/v1/customer-aliases": { status: 200, body: CONFIRMED },
  });
  openAt("/rules", { ...ME_ADMIN, permissions: ["mappings:read"] });
  const tabs = screen.getByRole("navigation", { name: "Rules & mappings" });
  expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Mappings"]);
  await screen.findByText("Acme Ltd");
  expect(screen.queryByRole("button", { name: /Confirm selected/ })).toBeNull();
});

test("a changed draft says it is not saved, and leaving asks: No stays with the draft, Yes leaves", async () => {
  rulesApi();
  const confirm = vi.fn(() => false);
  vi.stubGlobal("confirm", confirm);
  openAt("/rules");
  const pattern = await screen.findByLabelText("Value of condition 1 of rule 1");
  expect(screen.queryByText("Unsaved changes")).toBeNull();
  fireEvent.change(pattern, { target: { value: "^CHANGED" } });
  expect(screen.getByText("Unsaved changes")).toBeTruthy();

  const leave = () => {
    window.history.pushState(null, "", "/#/rules/mappings");
    act(() => { window.dispatchEvent(new HashChangeEvent("hashchange")); });
  };
  leave();
  expect(confirm).toHaveBeenCalledTimes(1);
  expect(window.location.hash).toBe("#/rules");
  expect((screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement).value).toBe("^CHANGED");

  confirm.mockReturnValue(true);
  leave();
  expect(window.location.hash).toBe("#/rules/mappings");
  expect(screen.queryByLabelText("Value of condition 1 of rule 1")).toBeNull();
});

test("an unchanged rule list lets you leave without a question", async () => {
  rulesApi();
  const confirm = vi.fn(() => false);
  vi.stubGlobal("confirm", confirm);
  openAt("/rules");
  await screen.findByLabelText("Value of condition 1 of rule 1");
  window.history.pushState(null, "", "/#/rules/mappings");
  act(() => { window.dispatchEvent(new HashChangeEvent("hashchange")); });
  expect(confirm).not.toHaveBeenCalled();
  expect(screen.queryByLabelText("Value of condition 1 of rule 1")).toBeNull();
});

test("mappings: both tables sort by a header", async () => {
  fakeApi({
    "GET /api/v1/customer-aliases/unmapped": { status: 200, body: QUEUE },
    "GET /api/v1/customer-aliases": { status: 200, body: { next_cursor: null, items: [
      ...CONFIRMED.items, { ...CONFIRMED.items[0], company: "Delta" }] } },
  });
  openAt("/rules/mappings", ANALYST);
  await screen.findByLabelText("AX customer for Acme Ltd");
  const [queue, confirmed] = screen.getAllByRole("table");
  const column = (table: HTMLElement, at: number) =>
    within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[at]!.textContent);
  fireEvent.click(within(queue!).getByRole("button", { name: "Devices" }));
  expect(column(queue!, 1)).toEqual(["Beta", "Acme Ltd"]);
  fireEvent.click(within(confirmed!).getByRole("button", { name: "3DT company" }));
  expect(column(confirmed!, 0)).toEqual(["Delta", "Gamma"]);
});

const GROUP = { key: "group", name_el: "Όμιλος", name_en: "Group" };
const DEMO = { key: "demo", name_el: "Μονάδες demo", name_en: "Demo units" };
const OWN_RULE = {
  category: "own", own_category: "group", applies_to: "all", valid_from: null, valid_to: null, note: null,
  conditions: [{ field: "customer", op: "is", value: "ACME SA" }],
};
const WITH_OWN = { ...RULES, categories: [GROUP, DEMO], rules: [...RULES.rules, OWN_RULE] };
type Sent = { categories: { key: string; name_el: string; name_en: string }[]; rules: Record<string, unknown>[] };
const sentDraft = (api: ReturnType<typeof rulesApi>) => api.calls.filter((c) => c.path === "/api/v1/rules/preview").at(-1)?.body as Sent;
const preview = () => fireEvent.click(screen.getByRole("button", { name: "Preview" }));

test("a category is added, named in both languages, and picked in a rule", async () => {
  const api = rulesApi();
  openAt("/rules?period=2026-11");
  fireEvent.click(await screen.findByRole("button", { name: "Add category" }));
  fireEvent.change(screen.getByLabelText("Greek name of category 1"), { target: { value: "Όμιλος" } });
  fireEvent.change(screen.getByLabelText("English name of category 1"), { target: { value: "Group" } });
  fireEvent.click(screen.getByRole("button", { name: "Add rule" }));
  const pick = screen.getByLabelText("Category of rule 2") as HTMLSelectElement;
  fireEvent.change(pick, { target: { value: within(pick).getByRole<HTMLOptionElement>("option", { name: "Group" }).value } });
  fireEvent.change(screen.getByLabelText("Field of condition 1 of rule 2"), { target: { value: "customer" } });
  fireEvent.change(screen.getByLabelText("Value of condition 1 of rule 2"), { target: { value: "ACME SA" } });
  preview();
  await screen.findByRole("region", { name: "Preview" });
  const sent = sentDraft(api);
  const key = sent.categories[0]!.key;
  expect(key).toMatch(/^[0-9a-z-]{1,64}$/);
  expect(sent.categories).toEqual([{ key, name_el: "Όμιλος", name_en: "Group" }]);
  expect(sent.rules[1]).toMatchObject({ category: "own", own_category: key, applies_to: "all", conditions: [{ field: "customer", value: "ACME SA" }] });
  // Back in a built-in category it is a plain rule again.
  fireEvent.change(pick, { target: { value: "once" } });
  preview();
  await waitFor(() => expect(sentDraft(api).rules[1]).toMatchObject({ category: "once", own_category: null, applies_to: "all" }));
});

test("Up and Down change the order sent", async () => {
  const api = rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  expect(await screen.findByRole("button", { name: "Move Group up" })).toHaveProperty("disabled", true);
  expect(screen.getByRole("button", { name: "Move Demo units down" })).toHaveProperty("disabled", true);
  fireEvent.click(screen.getByRole("button", { name: "Move Group down" }));
  preview();
  await waitFor(() => expect(sentDraft(api)?.categories.map((c) => c.key)).toEqual(["demo", "group"]));
  fireEvent.click(screen.getByRole("button", { name: "Move Group up" }));
  preview();
  await waitFor(() => expect(sentDraft(api).categories.map((c) => c.key)).toEqual(["group", "demo"]));
});

test("a category with rules cannot be deleted, and says why", async () => {
  const api = rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  expect(await screen.findByRole("button", { name: "Delete Group" })).toHaveProperty("disabled", true);
  expect(screen.getByText("1 rule. Remove or move its rules before deleting it.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Delete Demo units" }));
  expect(screen.queryByDisplayValue("Demo units")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Remove rule 2" }));
  expect(screen.getByRole("button", { name: "Delete Group" })).toHaveProperty("disabled", false);
  preview();
  await waitFor(() => expect(sentDraft(api)?.categories.map((c) => c.key)).toEqual(["group"]));
});

test("Applies to starts at All devices and is offered for own categories only", async () => {
  const api = rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  const applies = await screen.findByLabelText("What rule 2 applies to");
  expect((applies as HTMLSelectElement).selectedOptions[0]!.textContent).toBe("All devices");
  expect(screen.queryByLabelText("What rule 1 applies to")).toBeNull();
  expect(options("What rule 2 applies to")).toEqual(["all", "no_match", "td_only"]);
  expect([...(applies as HTMLSelectElement).options].at(-1)!.textContent).toBe("Only 3DT devices without a match");
  fireEvent.change(applies, { target: { value: "td_only" } });
  preview();
  await waitFor(() => expect(sentDraft(api)?.rules[1]).toMatchObject({ applies_to: "td_only" }));
});

test("AX product is offered in an own category, which also reaches billed devices", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  const field = await screen.findByLabelText("Field of condition 1 of rule 2");
  expect(within(field).getByRole("option", { name: "AX product" })).toBeTruthy();
  expect(within(screen.getByLabelText("Field of condition 1 of rule 1")).queryByRole("option", { name: "AX product" })).toBeNull();
});

test("the preview shows devices per category before and after", async () => {
  rulesApi({
    "GET /api/v1/rules": { status: 200, body: WITH_OWN },
    "POST /api/v1/rules/preview": { status: 200, body: { ...PREVIEW, categories: [{ key: "group", before: 0, after: 44 }, { key: "demo", before: 3, after: 0 }] } },
  });
  openAt("/rules?period=2026-11");
  await screen.findByRole("button", { name: "Delete Group" });
  preview();
  const table = await screen.findByRole("table", { name: "Devices per category" });
  const cells = (name: RegExp) => within(within(table).getByRole("row", { name })).getAllByRole("cell").map((c) => c.textContent);
  expect(cells(/^Group/)).toEqual(["0", "44"]);
  expect(cells(/^Demo units/)).toEqual(["3", "0"]);
});

test("changing only a name still needs a preview before saving", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  await screen.findByRole("button", { name: "Delete Group" });
  preview();
  await screen.findByRole("region", { name: "Preview" });
  fireEvent.change(screen.getByLabelText("What changed"), { target: { value: "x" } });
  const save = screen.getByRole("button", { name: "Save as new version" });
  expect(save).toHaveProperty("disabled", false);
  fireEvent.change(screen.getByLabelText("English name of category 1"), { target: { value: "New group" } });
  expect(save).toHaveProperty("disabled", true);
  expect(screen.getByText("Unsaved changes")).toBeTruthy();
});

test("without rules:edit the categories are read-only", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11", ANALYST);
  const list = await screen.findByRole("table", { name: "Categories" });
  expect(within(list).getByRole("row", { name: /Group/ }).textContent).toContain("Όμιλος");
  expect(within(list).queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button", { name: "Add category" })).toBeNull();
  const rule = within(screen.getByRole("table", { name: "Rules" })).getByRole("row", { name: /ACME SA/ });
  expect(rule.textContent).toContain("Group");
  expect(rule.textContent).toContain("All devices");
});

const twoConditions = { ...RULES, rules: [{ ...RULES.rules[0]!, conditions: [
  { field: "customer", op: "is", value: "ACME SA" }, { field: "3dt_company", op: "contains", value: "acme" }] }] };

test("Disregarded company keeps the company, and switching back brings every condition back", async () => {
  const api = rulesApi({ "GET /api/v1/rules": { status: 200, body: twoConditions } });
  openAt("/rules?period=2026-11");
  const pick = await screen.findByLabelText("Category of rule 1");
  const value = (n: number) => (screen.getByLabelText(`Value of condition ${n} of rule 1`) as HTMLInputElement);
  fireEvent.change(pick, { target: { value: "disregard" } });
  expect(value(1).value).toBe("acme");
  expect(screen.queryByLabelText("Value of condition 2 of rule 1")).toBeNull();
  fireEvent.change(value(1), { target: { value: "acme 2" } });
  fireEvent.change(pick, { target: { value: "once" } });
  preview();
  await waitFor(() => expect(sentDraft(api)?.rules[0]).toMatchObject({ category: "once", conditions: [
    { field: "customer", op: "is", value: "ACME SA" }, { field: "3dt_company", op: "contains", value: "acme 2" }] }));
});

test("removing a rule does not open the months of the next one", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules");
  (await screen.findByLabelText("From month of rule 1")).closest("details")!.open = true;
  fireEvent.click(screen.getByRole("button", { name: "Remove rule 1" }));
  expect((screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement).value).toBe("ACME SA");
  expect(screen.getByLabelText("From month of rule 1").closest("details")!.open).toBe(false);
});

test("a category moved to the top or bottom keeps the keyboard focus in its row", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: { ...WITH_OWN, categories: [GROUP, DEMO, { key: "x", name_el: "Χ", name_en: "Third" }] } } });
  openAt("/rules");
  const press = (name: string) => { const b = screen.getByRole("button", { name }); b.focus(); fireEvent.click(b); };
  await screen.findByRole("button", { name: "Move Group down" });
  press("Move Group down");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Move Group down" }));
  press("Move Group down");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Move Group up" }));
  press("Move Demo units down");
  press("Move Demo units up");
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Move Demo units down" }));
});

const LIST = "860 123\n860124, 860125;\n860123\n";
const SERIALS = { ...WITH_OWN, rules: [{ ...WITH_OWN.rules[1]!, conditions: [{ field: "serial", op: "one_of", value: LIST }] }] };

test("a list is offered for serial numbers only, and the AX serial in own categories only", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules");
  const field = await screen.findByLabelText("Field of condition 1 of rule 2");
  expect(options("Comparison of condition 1 of rule 2")).not.toContain("one_of");
  fireEvent.change(field, { target: { value: "ax_serial" } });
  expect(options("Comparison of condition 1 of rule 2")).toEqual(["is", "contains", "starts_with", "one_of"]);
  expect(options("Field of condition 1 of rule 1")).not.toContain("ax_serial");
});

test("a pasted list keeps its lines, counts each serial once and is sent as typed", async () => {
  const api = rulesApi({ "GET /api/v1/rules": { status: 200, body: WITH_OWN } });
  openAt("/rules?period=2026-11");
  fireEvent.change(await screen.findByLabelText("Field of condition 1 of rule 2"), { target: { value: "serial" } });
  fireEvent.change(screen.getByLabelText("Comparison of condition 1 of rule 2"), { target: { value: "one_of" } });
  const box = screen.getByLabelText("Value of condition 1 of rule 2");
  expect(box.tagName).toBe("TEXTAREA");
  fireEvent.change(box, { target: { value: LIST } });
  expect(screen.getByText("Serial numbers in the list: 3 (at most 1000)")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Preview" }));
  await screen.findByRole("region", { name: "Preview" });
  expect(previewed(api)[1]!.conditions).toEqual([{ field: "serial", op: "one_of", value: LIST }]);
});

test("leaving a list, by comparison or by field, keeps its first serial", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: SERIALS } });
  openAt("/rules");
  const value = () => (screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement).value;
  fireEvent.change(await screen.findByLabelText("Comparison of condition 1 of rule 1"), { target: { value: "is" } });
  expect(value()).toBe("860123");
  fireEvent.change(screen.getByLabelText("Comparison of condition 1 of rule 1"), { target: { value: "one_of" } });
  fireEvent.change(screen.getByLabelText("Value of condition 1 of rule 1"), { target: { value: LIST } });
  fireEvent.change(screen.getByLabelText("Field of condition 1 of rule 1"), { target: { value: "customer" } });
  expect((screen.getByLabelText("Comparison of condition 1 of rule 1") as HTMLSelectElement).value).toBe("is");
  expect(value()).toBe("860123");
});

test("a serial number has no suggestions", async () => {
  const api = rulesApi({ "GET /api/v1/runs": { status: 200, body: { items: RUNS, next_cursor: null } } });
  openAt("/rules?period=2026-11");
  fireEvent.change(await screen.findByLabelText("Field of condition 1 of rule 1"), { target: { value: "unit_status" } });
  const value = screen.getByLabelText("Value of condition 1 of rule 1") as HTMLInputElement;
  fireEvent.focus(value);
  expect([...(value.list?.options ?? [])].map((o) => o.value)).toEqual(["Active", "Inactive"]);
  fireEvent.change(screen.getByLabelText("Field of condition 1 of rule 1"), { target: { value: "serial" } });
  expect([...(value.list?.options ?? [])]).toEqual([]);
  expect(api.calls.some((c) => c.path.endsWith("/filter-values"))).toBe(false);
});

test("read-only, a list shows how many serials it has and opens to show them", async () => {
  rulesApi({ "GET /api/v1/rules": { status: 200, body: SERIALS } });
  openAt("/rules", ANALYST);
  const count = await screen.findByText("Serial numbers in the list: 3 (at most 1000)");
  expect(count.closest("details")!.open).toBe(false);
  expect(screen.getByText("860123, 860124, 860125")).toBeTruthy();
});
