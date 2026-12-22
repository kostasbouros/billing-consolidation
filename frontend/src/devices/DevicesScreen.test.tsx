import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, expect, test, vi } from "vitest";
import { DevicesScreen } from "./DevicesScreen";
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
  render(<DevicesScreen />);
}

test("a thousand loaded devices draw fewer than a hundred rows", async () => {
  devicesApi(1000);
  openAt("/devices?period=2026-11&run=12");
  expect(await screen.findByText("D0")).toBeTruthy();
  const drawn = screen.getAllByRole("row").length;
  expect(drawn).toBeGreaterThan(1);
  expect(drawn).toBeLessThan(100);
  expect(screen.getByText(/1,000 devices loaded|1000 devices loaded/)).toBeTruthy();
});

test("scrolling near the end loads the next page", async () => {
  const asked = devicesApi(1000);
  openAt("/devices?period=2026-11&run=12");
  await screen.findByText("D0");
  expect(asked).toHaveLength(1);
  const scroller = screen.getByTestId("device-scroller");
  await act(async () => {
    scroller.scrollTop = 999 * 36;
    fireEvent.scroll(scroller);
  });
  await waitFor(() => expect(asked).toHaveLength(2));
  expect(asked[1]!.get("cursor")).toBe("p2");
});

test("the address's filters reach the request and fill the filter bar", async () => {
  const asked = devicesApi(3);
  openAt("/devices?period=2026-11&run=12&outcome=unexplained&customer=C7");
  await screen.findByText("D0");
  expect(asked[0]!.get("outcome")).toBe("unexplained");
  expect(asked[0]!.get("customer")).toBe("C7");
  expect((screen.getByLabelText("Outcome") as HTMLSelectElement).value).toBe("unexplained");
  expect((screen.getByLabelText("Customer") as HTMLInputElement).value).toBe("C7");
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
  await waitFor(() => expect(window.location.hash).toContain("company=Acme"));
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
