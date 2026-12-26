import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, expect, test, vi } from "vitest";
import { DevicesScreen } from "./DevicesScreen";
import { setLanguage } from "../i18n";
import { DistributorsProvider } from "../imports/DistributorNames";
import { CategoriesProvider } from "../rules/categories";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { device } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// The test page has no layout: give every box the size of a list on a laptop screen.
const size = { clientHeight: 800, clientWidth: 1200 };
const saved = Object.keys(size).map((k) => [k, Object.getOwnPropertyDescriptor(HTMLElement.prototype, k)] as const);
beforeAll(() => {
  for (const [k, v] of Object.entries(size)) Object.defineProperty(HTMLElement.prototype, k, { configurable: true, get: () => v });
});
afterAll(() => {
  for (const [k, d] of saved) if (d) Object.defineProperty(HTMLElement.prototype, k, d);
});


/** A fetch answering device pages: `first` rows on the first page, then one last row. */
function devicesApi(first: number) {
  const asked: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    if (url.pathname.endsWith("/history")) return new Response("[]", { status: 200, headers: { "content-type": "application/json" } });
    asked.push(url.searchParams);
    const cursor = url.searchParams.get("cursor");
    const items = cursor ? [device("LAST")] : Array.from({ length: first }, (_, i) => device(`D${i}`));
    return new Response(JSON.stringify({ items, next_cursor: cursor ? null : "p2" }),
      { status: 200, headers: { "content-type": "application/json" } });
  });
  return asked;
}

function openAt(hash: string) {
  window.history.replaceState(null, "", `/#${hash}`);
  render(<DevicesScreen me={{ ...ME_ADMIN, permissions: ["runs:read", "lists:export"] }} />);
}

test("a thousand loaded devices draw fewer than a hundred rows", async () => {
  devicesApi(1000);
  openAt("/devices?period=2026-11&run=12");
  expect(await screen.findByText("D0")).toBeTruthy();
  // Both pages load in the background: 1,000 on the first, one ("LAST") on the second.
  expect(await screen.findByText(/1,001 devices loaded|1001 devices loaded/)).toBeTruthy();
  const drawn = screen.getAllByRole("row").length;
  expect(drawn).toBeGreaterThan(1);
  expect(drawn).toBeLessThan(100);
});

/** A fetch answering `pages` pages of 100 devices in turn (P1-0 … P1-99, then P2-0 …), optionally
 * failing or holding one cursor. 100 rows keep the end of the list far from the rows drawn, so a
 * page that comes is asked for by the background loading, not by scrolling. */
function pagedApi(pages: number, opts: { fail?: () => boolean; hold?: Promise<void>; holdCursor?: string } = {}) {
  const asked: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    if (url.pathname.endsWith("/history")) return new Response("[]", { status: 200, headers: { "content-type": "application/json" } });
    asked.push(url.searchParams);
    const n = Number(url.searchParams.get("cursor")?.slice(1) ?? "1");
    if (opts.holdCursor && url.searchParams.get("cursor") === opts.holdCursor && !url.searchParams.get("outcome")) await opts.hold;
    if (n === 2 && opts.fail?.()) return new Response(null, { status: 500 });
    const tag = url.searchParams.get("outcome") ?? "P";
    const items = Array.from({ length: 100 }, (_, i) => device(`${tag}${n}-${i}`));
    return new Response(JSON.stringify({ items, next_cursor: n < pages ? `p${n + 1}` : null }),
      { status: 200, headers: { "content-type": "application/json" } });
  });
  return asked;
}

test("every page is asked for without scrolling, until the last", async () => {
  const asked = pagedApi(3);
  openAt("/devices?period=2026-11&run=12");
  expect(await screen.findByText("300 devices loaded")).toBeTruthy();
  expect(asked.map((q) => q.get("cursor"))).toEqual([null, "p2", "p3"]);
  expect(screen.queryByText(/Loading more/)).toBeNull();
});

test("a failed page stops the loading until Retry, which carries on to the end", async () => {
  let fail = true;
  const asked = pagedApi(3, { fail: () => fail });
  openAt("/devices?period=2026-11&run=12");
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
  await new Promise((r) => setTimeout(r, 20));
  expect(asked.map((q) => q.get("cursor"))).toEqual([null, "p2"]);
  fail = false;
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(await screen.findByText("300 devices loaded")).toBeTruthy();
});

test("new filters while a page is pending ask for no more pages of the old filters", async () => {
  let release!: () => void;
  const hold = new Promise<void>((r) => (release = r));
  const asked = pagedApi(3, { hold, holdCursor: "p2" });
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("P1-0");
  await waitFor(() => expect(asked.map((q) => q.get("cursor"))).toEqual([null, "p2"]));
  act(() => {
    window.history.replaceState(null, "", "/#/devices?period=2026-11&run=12&outcome=ax_only");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("ax_only1-0")).toBeTruthy();
  expect(await screen.findByText("300 devices loaded")).toBeTruthy();
  release();
  await new Promise((r) => setTimeout(r, 20));
  const old = asked.filter((q) => !q.get("outcome")).map((q) => q.get("cursor"));
  expect(old).toEqual([null, "p2"]);
});

test("the address's filters reach the request and fill the filter bar", async () => {
  const asked = devicesApi(3);
  openAt("/devices?period=2026-11&run=12&outcome=unexplained&customer=C7");
  await screen.findByText("D0");
  expect(asked[0]!.get("outcome")).toBe("unexplained");
  expect(asked[0]!.get("customer")).toBe("C7");
  expect((screen.getByLabelText("Outcome") as HTMLSelectElement).value).toBe("unexplained");
  expect((screen.getByLabelText("Customer (exact)") as HTMLInputElement).value).toBe("C7");
});

test("choosing a filter puts it in the address and asks again", async () => {
  const asked = devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D0");
  fireEvent.change(screen.getByLabelText("Unit status"), { target: { value: "Inactive" } });
  await waitFor(() => expect(window.location.hash).toContain("unit_status=Inactive"));
  await waitFor(() => expect(asked.at(-1)!.get("unit_status")).toBe("Inactive"));
});

test("a typed filter applies on Enter", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D0");
  const company = screen.getByLabelText("Company");
  fireEvent.change(company, { target: { value: "Acme" } });
  expect(window.location.hash).not.toContain("company");
  fireEvent.keyDown(company, { key: "Enter" });
  await waitFor(() => expect(window.location.hash).toContain("company=%7EAcme"));
});

test("typed text matches part of a name, whatever its case, on the loaded devices", async () => {
  const asked: URLSearchParams[] = [];
  const items = [device("D1", { td_company: "PKEA_BBP" }), device("D2", { td_company: "PKEA" }), device("D3", { td_company: "ΆΛΦΑ" })];
  vi.stubGlobal("fetch", async (input: Request) => {
    asked.push(new URL(input.url).searchParams);
    return new Response(JSON.stringify({ items, next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } });
  });
  openAt("/devices?period=2026-11&run=12&company=~pkea");
  expect(await screen.findByText("2 devices found")).toBeTruthy();
  expect(screen.queryByText("D3")).toBeNull();
  // The API matches whole values, so it is not asked for this one.
  expect(asked[0]!.get("company")).toBeNull();
  const company = screen.getByLabelText("Company") as HTMLInputElement;
  expect(company.value).toBe("pkea");
  fireEvent.change(company, { target: { value: "αλφα" } });
  fireEvent.keyDown(company, { key: "Enter" });
  expect(await screen.findByText("1 device found")).toBeTruthy();
  expect(screen.getByText("D3")).toBeTruthy();
});

test("leaving a link's exact filter untouched keeps it exact", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12&company=PKEA");
  await screen.findByText("D0");
  fireEvent.blur(screen.getByLabelText("Company (exact)"));
  expect(window.location.hash).toContain("company=PKEA");
});

test("a row opens from the button in its first cell, which Tab reaches", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  fireEvent.click(await screen.findByRole("button", { name: "D1" }));
  expect(await screen.findByRole("dialog", { name: /D1/ })).toBeTruthy();
});

test("clear filters keeps the month", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12&outcome=unexplained");
  await screen.findByText("D0");
  fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-11&run=12"));
});

test("j moves the selected row", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D0");
  fireEvent.keyDown(document.body, { key: "j" });
  fireEvent.keyDown(document.body, { key: "j" });
  const selected = screen.getAllByRole("row").filter((r) => r.getAttribute("aria-selected") === "true");
  expect(selected.map((r) => r.textContent)).toEqual([expect.stringContaining("D1")]);
});

test("End on a row selects the last loaded device and Home the first", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("LAST");
  const selectedText = () => screen.getAllByRole("row").filter((r) => r.getAttribute("aria-selected") === "true").map((r) => r.textContent);
  const first = screen.getAllByRole("row").find((r) => r.getAttribute("data-row") === "0")!;
  fireEvent.keyDown(first, { key: "End" });
  expect(selectedText()).toEqual([expect.stringContaining("LAST")]);
  const last = screen.getAllByRole("row").find((r) => r.getAttribute("aria-selected") === "true")!;
  fireEvent.keyDown(last, { key: "Home" });
  expect(selectedText()).toEqual([expect.stringContaining("D0")]);
});

test("no run for the month says so", () => {
  devicesApi(0);
  openAt("/devices?period=2026-11");
  expect(screen.getByText("No published run for this month")).toBeTruthy();
});

test("a filter with no devices says so", async () => {
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ items: [], next_cursor: null }),
    { status: 200, headers: { "content-type": "application/json" } }));
  openAt("/devices?period=2026-11&run=12&outcome=ax_only");
  expect(await screen.findByText("No rows")).toBeTruthy();
});

test("j then Enter opens the drawer of the second device, Esc closes it", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D0");
  fireEvent.keyDown(document.body, { key: "j" });
  fireEvent.keyDown(document.body, { key: "j" });
  fireEvent.keyDown(document.body, { key: "Enter" });
  expect(screen.getByRole("dialog", { name: "Device D1" })).toBeTruthy();
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("a click on a row opens its drawer", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D2");
  fireEvent.click(screen.getByText("D2"));
  expect(screen.getByRole("dialog", { name: "Device D2" })).toBeTruthy();
});

test("a failed later page says so beside the count and Retry asks for it again", async () => {
  let fail = true;
  const asked: (string | null)[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    const cursor = url.searchParams.get("cursor");
    asked.push(cursor);
    if (cursor && fail) return new Response(null, { status: 500 });
    const items = cursor ? [device("LAST")] : Array.from({ length: 3 }, (_, i) => device(`D${i}`));
    return new Response(JSON.stringify({ items, next_cursor: cursor ? null : "p2" }), { status: 200, headers: { "content-type": "application/json" } });
  });
  openAt("/devices?period=2026-11&run=12");
  expect(await screen.findByText("Could not load this list")).toBeTruthy();
  expect(screen.getByText("D0")).toBeTruthy();
  expect(screen.queryByText(/Loading more/)).toBeNull();
  fail = false;
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(await screen.findByText("LAST")).toBeTruthy();
  expect(asked.filter((c) => c === "p2")).toHaveLength(2);
});

test("a month whose run has no results shows no devices of the month before", async () => {
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    if (url.pathname.includes("/runs/13/")) return new Response(null, { status: 409 });
    return new Response(JSON.stringify({ items: [device("NOV1")], next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } });
  });
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("NOV1");
  act(() => {
    window.history.replaceState(null, "", "/#/devices?period=2026-12&run=13");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("This month's run has no results")).toBeTruthy();
  expect(screen.queryByText("NOV1")).toBeNull();
});

test("from a focused button, j j Enter opens the second device and leaves the button alone; Esc gives focus back to that row", async () => {
  devicesApi(3);
  openAt("/devices?period=2026-11&run=12&outcome=unexplained");
  await screen.findByText("D0");
  screen.getByRole("button", { name: "Clear filters" }).focus();
  fireEvent.keyDown(document.activeElement!, { key: "j" });
  fireEvent.keyDown(document.activeElement!, { key: "j" });
  fireEvent.keyDown(document.activeElement!, { key: "Enter" });
  expect(window.location.hash).toContain("outcome=unexplained");
  expect(screen.getByRole("dialog", { name: "Device D1" })).toBeTruthy();
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(document.activeElement?.textContent).toContain("D1");
  expect(document.activeElement?.getAttribute("role")).toBe("row");
});

test("a KPI card's list is asked for by name, titled, and can be left", async () => {
  const asked = devicesApi(3);
  openAt("/devices?period=2026-11&run=12&list=new_unexplained&region=greece");
  expect(await screen.findByRole("heading", { name: "New unexplained" })).toBeTruthy();
  await waitFor(() => expect(asked.length).toBeGreaterThan(0));
  expect(asked[0]!.get("list")).toBe("new_unexplained");
  expect(asked[0]!.get("region")).toBe("greece");
  fireEvent.click(screen.getByRole("button", { name: "Show all devices" }));
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-11&run=12&region=greece"));
});

test("blank and unexplained-group filters are asked of the server, and a value takes the blank's place", async () => {
  const asked = pagedApi(1);
  openAt("/devices?period=2026-11&run=12&unexplained_group=company_in_ax&blank=product&blank=region");
  expect(await screen.findByText("100 devices loaded")).toBeTruthy();
  expect(asked[0]!.getAll("blank")).toEqual(["product", "region"]);
  expect(asked[0]!.get("unexplained_group")).toBe("company_in_ax");
  const blank = screen.getByLabelText("With no value for") as HTMLSelectElement;
  expect(blank.selectedOptions[0]!.textContent).toBe("Product, Invoice region");
  fireEvent.change(screen.getByLabelText("Invoice region"), { target: { value: "greece" } });
  await waitFor(() => expect(window.location.hash).toContain("region=greece"));
  expect(window.location.hash).toContain("blank=product");
  expect(window.location.hash).not.toContain("blank=region");
  fireEvent.change(screen.getByLabelText("With no value for"), { target: { value: "region" } });
  await waitFor(() => expect(window.location.hash).toContain("blank=region"));
  expect(window.location.hash).not.toContain("region=greece");
});

test("the list behind the matched card has its own title", async () => {
  const asked = pagedApi(1);
  openAt("/devices?period=2026-11&run=12&list=matched");
  expect(await screen.findByRole("heading", { name: "Matched, on the 3DT invoice" })).toBeTruthy();
  expect(asked[0]!.get("list")).toBe("matched");
});

test("a column of the files that a widget opened is asked of the server, shown, and can be taken away", async () => {
  const asked = pagedApi(1);
  openAt("/devices?period=2026-11&run=12&ax.service_start.year=2024&unit.make=BMW&blank=ax.sector");
  expect(await screen.findByText("100 devices loaded")).toBeTruthy();
  expect(asked[0]!.getAll("field")).toEqual(["ax.service_start.year=2024", "unit.make=BMW"]);
  expect(asked[0]!.getAll("blank")).toEqual(["ax.sector"]);
  expect((screen.getByLabelText("With no value for") as HTMLSelectElement).selectedOptions[0]!.textContent).toBe("Customer sector");
  fireEvent.click(screen.getByRole("button", { name: /Service start: year: 2024/ }));
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-11&run=12&unit.make=BMW&blank=ax.sector"));
});

/** A fetch answering one page with the given devices. */
function onePage(...items: ReturnType<typeof device>[]) {
  const asked: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (input: Request) => {
    const url = new URL(input.url);
    if (url.pathname.endsWith("/history")) return new Response("[]", { status: 200, headers: { "content-type": "application/json" } });
    asked.push(url.searchParams);
    return new Response(JSON.stringify({ items, next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } });
  });
  return asked;
}

test.each([
  ["the whole ID", "350000000000017", ["350000000000017"]],
  ["its last digits", "0017", ["350000000000017"]],
  ["an ID pasted with spaces", " 35 000000 000001 7 ", ["350000000000017"]],
  ["letters in another case", "ab-9", ["AB-900"]],
])("the Device box finds a device by %s, on the loaded rows", async (_, typed, found) => {
  const asked = onePage(device("350000000000017"), device("350000000000025"), device("AB-900"));
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("AB-900");
  const box = screen.getByRole("searchbox", { name: "Device" });
  fireEvent.change(box, { target: { value: typed } });
  fireEvent.keyDown(box, { key: "Enter" });
  expect(await screen.findByText("1 device found")).toBeTruthy();
  expect(screen.getAllByRole("row").slice(1).map((r) => r.querySelector("button")!.textContent)).toEqual(found);
  expect(asked.every((q) => q.get("device") === null)).toBe(true);
});

test("a device that is not in the month's run says so", async () => {
  onePage(device("350000000000017"));
  openAt("/devices?period=2026-11&run=12&device=~999");
  expect(await screen.findByText("No rows")).toBeTruthy();
  expect((screen.getByRole("searchbox", { name: "Device" }) as HTMLInputElement).value).toBe("999");
});

test("a card's list narrowed to a device can be copied, but Excel, which holds the whole list, waits", async () => {
  onePage(device("350000000000017"), device("350000000000025"));
  openAt("/devices?period=2026-11&run=12&list=new_unexplained&device=~0017");
  expect(await screen.findByText("1 device found")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Copy" })).toHaveProperty("disabled", false);
  expect(screen.getByRole("button", { name: "Download Excel" })).toHaveProperty("disabled", true);
});

const shownKeys = () => screen.getAllByRole("row").slice(1).map((r) => r.querySelector("button")!.textContent);
const THREE = [device("B", { td_company: "Beta" }), device("C"), device("A", { td_company: "Alpha" })];

test("a header sorts the devices, a second click reverses, and blanks stay last", async () => {
  onePage(...THREE);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("3 devices loaded");
  expect(shownKeys()).toEqual(["B", "C", "A"]);
  const header = screen.getByRole("columnheader", { name: "Company" });
  expect(header.getAttribute("aria-sort")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Company" }));
  expect(shownKeys()).toEqual(["A", "B", "C"]);
  expect(header.getAttribute("aria-sort")).toBe("ascending");
  fireEvent.click(screen.getByRole("button", { name: "Company" }));
  expect(shownKeys()).toEqual(["B", "A", "C"]);
  expect(header.getAttribute("aria-sort")).toBe("descending");
});

test("j, Enter and the drawer follow the sorted order, and the open device stays when the order changes", async () => {
  onePage(...THREE);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("3 devices loaded");
  const sort = screen.getByRole("button", { name: "Device" });
  sort.focus();
  fireEvent.click(sort);
  expect(shownKeys()).toEqual(["A", "B", "C"]);
  fireEvent.keyDown(document.body, { key: "j" });
  fireEvent.keyDown(document.activeElement!, { key: "Enter" });
  expect(screen.getByRole("dialog", { name: "Device A" })).toBeTruthy();
  fireEvent.click(sort);
  expect(shownKeys()).toEqual(["C", "B", "A"]);
  expect(screen.getByRole("dialog", { name: "Device A" })).toBeTruthy();
});

test("sorting keeps the ticks on their devices", async () => {
  onePage(...THREE);
  window.history.replaceState(null, "", "/#/devices?period=2026-11&run=12");
  render(<DevicesScreen me={{ ...ME_ADMIN, permissions: ["runs:read", "cases:work"] }} />);
  fireEvent.click(await screen.findByRole("checkbox", { name: "Select B" }));
  fireEvent.click(screen.getByRole("button", { name: "Device" }));
  expect(shownKeys()).toEqual(["A", "B", "C"]);
  expect((screen.getByRole("checkbox", { name: "Select B" }) as HTMLInputElement).checked).toBe(true);
  expect((screen.getByRole("checkbox", { name: "Select A" }) as HTMLInputElement).checked).toBe(false);
});

test("a sort chosen while devices load waits for the last one, and says so", async () => {
  let release!: () => void;
  const hold = new Promise<void>((r) => (release = r));
  vi.stubGlobal("fetch", async (input: Request) => {
    const cursor = new URL(input.url).searchParams.get("cursor");
    if (cursor) await hold;
    const items = cursor ? [device("A")] : [device("C"), device("B")];
    return new Response(JSON.stringify({ items, next_cursor: cursor ? null : "p2" }), { status: 200, headers: { "content-type": "application/json" } });
  });
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("C");
  fireEvent.click(screen.getByRole("button", { name: "Device" }));
  expect(shownKeys()).toEqual(["C", "B"]);
  expect(screen.getByText(/sorted once all are loaded/)).toBeTruthy();
  release();
  await screen.findByText("3 devices loaded");
  expect(shownKeys()).toEqual(["A", "B", "C"]);
});

test("the inactive devices that AX does not bill can be picked as an outcome", async () => {
  devicesApi(1);
  openAt("/devices?period=2026-11&run=12&outcome=inactive_not_billed");
  const outcome = await screen.findByLabelText("Outcome") as HTMLSelectElement;
  expect(outcome.value).toBe("inactive_not_billed");
  expect(outcome.selectedOptions[0]!.textContent).toBe("Inactive, not billed");
});

const CATEGORIES = [
  { key: "old", name_el: "Όμιλος", name_en: "Group", in_use: false }, // deleted, then made again
  { key: "group", name_el: "Όμιλος", name_en: "Group", in_use: true },
];

function openWithCategories(hash: string, categories = CATEGORIES) {
  const api = fakeApi({
    "GET /api/v1/rule-categories": { status: 200, body: categories },
    "GET /api/v1/runs/12/devices": { status: 200, body: { items: [device("D1", { category: "group", outcome: "matched_id" }), device("D2")], next_cursor: null } },
  });
  window.history.replaceState(null, "", `/#${hash}`);
  render(<CategoriesProvider on><DevicesScreen me={{ ...ME_ADMIN, permissions: ["runs:read"] }} /></CategoriesProvider>);
  return api;
}

test("a device's own category has a column, named in the interface's language", async () => {
  openWithCategories("/devices?period=2026-11&run=12");
  expect(await screen.findByRole("cell", { name: "Group" })).toBeTruthy();
  expect(screen.getByRole("columnheader", { name: "Category" })).toBeTruthy();
  await act(() => setLanguage("el"));
  expect(await screen.findByRole("cell", { name: "Όμιλος" })).toBeTruthy();
  await act(() => setLanguage("en"));
});

test("the category filter offers every category, asks the server and says its total holds matched devices", async () => {
  const api = openWithCategories("/devices?period=2026-11&run=12");
  const pick = await screen.findByLabelText("Category");
  expect(Array.from(pick.querySelectorAll("option")).map((o) => o.textContent)).toEqual(["All", "Group", "Group (deleted)"]);
  expect(screen.queryByText(/can include matched devices/)).toBeNull();
  fireEvent.change(pick, { target: { value: "group" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("category=group"));
  expect(window.location.hash).toContain("category=group");
  expect(screen.getByText(/can include matched devices/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("With no value for"), { target: { value: "category" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("blank=category"));
  expect(api.calls.at(-1)!.query).not.toContain("category=group");
});

test("without any own category there is no column and no filter for it", async () => {
  openWithCategories("/devices?period=2026-11&run=12", []);
  await screen.findByText("D1");
  expect(screen.queryByRole("columnheader", { name: "Category" })).toBeNull();
  expect(screen.queryByLabelText("Category")).toBeNull();
});

const DISTRIBUTORS = [{ id: 1, name: "Brinks", region: null, removed: true }, { id: 2, name: "Kenya", region: null, removed: false }];

function openWithDistributors(hash: string, known = DISTRIBUTORS) {
  const api = fakeApi({
    "GET /api/v1/distributors": { status: 200, body: known },
    "GET /api/v1/runs/12/devices": { status: 200, body: { items: [device("D1", { distributor_id: 2 }), device("D2", { distributor_id: 1 }), device("D3")], next_cursor: null } },
  });
  window.history.replaceState(null, "", `/#${hash}`);
  render(<DistributorsProvider on><DevicesScreen me={{ ...ME_ADMIN, permissions: ["runs:read"] }} /></DistributorsProvider>);
  return api;
}

test("a device's distributor has a column, a line in the drawer and a filter", async () => {
  const api = openWithDistributors("/devices?period=2026-11&run=12");
  for (const name of ["Kenya", "Brinks (removed)", "No distributor"]) expect(await screen.findByRole("cell", { name })).toBeTruthy();
  fireEvent.click(screen.getByText("D1"));
  expect(await screen.findByText("Distributor: Kenya")).toBeTruthy();
  const pick = screen.getByLabelText("Distributor");
  expect(Array.from(pick.querySelectorAll("option")).map((o) => o.textContent)).toEqual(["All", "Kenya", "Brinks (removed)"]);
  fireEvent.change(pick, { target: { value: "2" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("distributor=2"));
  fireEvent.change(screen.getByLabelText("With no value for"), { target: { value: "distributor" } });
  await waitFor(() => expect(api.calls.at(-1)!.query).toContain("blank=distributor"));
  expect(api.calls.at(-1)!.query).not.toContain("distributor=2");
});

test("without any distributor there is no column and no filter for it", async () => {
  openWithDistributors("/devices?period=2026-11&run=12", []);
  await screen.findByText("D1");
  expect(screen.queryByRole("columnheader", { name: "Distributor" })).toBeNull();
  expect(screen.queryByLabelText("Distributor")).toBeNull();
});
