import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach, expect, test, vi } from "vitest";
import { fakeApi, ME_ADMIN } from "../testing/fakeApi";
import { DeviceDrawer } from "./DeviceDrawer";
import { DevicesScreen } from "./DevicesScreen";
import { device } from "./testing";

// The test page has no layout: give every box the size of a list on a laptop screen.
const size = { clientHeight: 800, clientWidth: 1200 };
const saved = Object.keys(size).map((k) => [k, Object.getOwnPropertyDescriptor(HTMLElement.prototype, k)] as const);
beforeAll(() => {
  for (const [k, v] of Object.entries(size)) Object.defineProperty(HTMLElement.prototype, k, { configurable: true, get: () => v });
});
afterAll(() => {
  for (const [k, d] of saved) if (d) Object.defineProperty(HTMLElement.prototype, k, d);
});

const asked = vi.fn<(text?: string) => boolean>();
beforeEach(() => { asked.mockReset().mockReturnValue(true); vi.stubGlobal("confirm", asked); });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const mark = (product: string | null, status: string | null) => ({ product, status, note: null, by: null, at: "2026-12-24T05:00:00Z" });
const ITEMS = [
  device("D1", { td_company: "ACME" }),
  device("D2", { td_company: "Acme Rentals", mark: mark("SFM", "other") }),
  device("D3", { td_company: "BETA" }),
];
const LIST = "GET /api/v1/runs/12/devices";
const MARK = "POST /api/v1/device-marks";

function open(hash = "", permissions = ["runs:read", "cases:read", "cases:work"]) {
  const api = fakeApi({
    [LIST]: { status: 200, body: { items: ITEMS, next_cursor: null } },
    "GET /api/v1/device-marks/products": { status: 200, body: ["SFM", "WITH U CAR"] },
    [MARK]: { status: 201, body: { batch_id: 7, devices: 2, cases: 1 } },
    "POST /api/v1/device-marks/7/undo": { status: 200, body: { devices: 2, cases: 1 } },
  });
  window.history.replaceState(null, "", `/#/devices?period=2026-11&run=12${hash}`);
  render(<DevicesScreen me={{ ...ME_ADMIN, permissions }} />);
  return api;
}
const sent = (api: ReturnType<typeof fakeApi>) => api.calls.filter((c) => c.method === "POST");
const bar = () => screen.findByRole("group", { name: "Set by hand" });

test("Select all takes every device the filters find, and one change goes to all of them", async () => {
  const api = open("&company=~acme");
  fireEvent.click(await screen.findByRole("button", { name: "Select all (2)" }));
  const group = await bar();
  await within(group).findByRole("option", { name: "WITH U CAR" });
  fireEvent.change(within(group).getByLabelText("Product"), { target: { value: "WITH U CAR" } });
  fireEvent.change(within(group).getByLabelText("Status"), { target: { value: "not_billable" } });
  fireEvent.change(within(group).getByLabelText("Note (optional)"), { target: { value: " By phone " } });
  fireEvent.click(within(group).getByRole("button", { name: "Apply to 2 devices" }));
  expect(await screen.findByText(/2 devices changed\. 1 case resolved\./)).toBeTruthy();
  expect(sent(api).map((c) => c.body)).toEqual([
    { device_keys: ["D1", "D2"], product: "WITH U CAR", status: "not_billable", note: "By phone" },
  ]);
  expect(asked.mock.calls[0]![0]).toContain("Set this on 2 devices?\nProduct: WITH U CAR\nStatus: Not billable\nTheir open cases");
  // The list is asked for again, and nothing stays ticked.
  await waitFor(() => expect(api.calls.filter((c) => c.path.endsWith("/devices"))).toHaveLength(2));
  expect(screen.queryByRole("group", { name: "Set by hand" })).toBeNull();
});

test("Undo takes the last change back", async () => {
  const api = open();
  fireEvent.click(await screen.findByLabelText("Select D3"));
  const group = await bar();
  fireEvent.change(within(group).getByLabelText("Status"), { target: { value: "other" } });
  fireEvent.click(within(group).getByRole("button", { name: "Apply to 1 device" }));
  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect(await screen.findByText("The change was undone.")).toBeTruthy();
  expect(sent(api).at(-1)!.path).toBe("/api/v1/device-marks/7/undo");
});

test("an undo that is refused says why", async () => {
  const api = open();
  api.replies["POST /api/v1/device-marks/7/undo"] = { status: 409, body: { title: "x" } };
  fireEvent.click(await screen.findByLabelText("Select D3"));
  const group = await bar();
  fireEvent.change(within(group).getByLabelText("Status"), { target: { value: "other" } });
  fireEvent.click(within(group).getByRole("button", { name: "Apply to 1 device" }));
  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));
  expect((await screen.findByRole("alert")).textContent).toContain("It cannot be undone");
});

test("nothing is sent without a choice, without the confirmation, and Remove sends null", async () => {
  const api = open();
  fireEvent.click(await screen.findByLabelText("Select D2"));
  const group = await bar();
  const apply = within(group).getByRole("button", { name: "Apply to 1 device" }) as HTMLButtonElement;
  expect(apply.disabled).toBe(true);
  fireEvent.change(within(group).getByLabelText("Product"), { target: { value: "-" } });
  asked.mockReturnValue(false);
  fireEvent.click(apply);
  expect(sent(api)).toEqual([]);
  asked.mockReturnValue(true);
  fireEvent.click(apply);
  await waitFor(() => expect(sent(api).map((c) => c.body)).toEqual([{ device_keys: ["D2"], product: null }]));
});

test("a refused change keeps the ticks and shows the reason", async () => {
  const api = open();
  api.replies[MARK] = { status: 422, body: { title: "That product is in no confirmed agreements file" } };
  fireEvent.click(await screen.findByLabelText("Select D1"));
  const group = await bar();
  fireEvent.change(within(group).getByLabelText("Status"), { target: { value: "other" } });
  fireEvent.click(within(group).getByRole("button", { name: "Apply to 1 device" }));
  expect((await screen.findByRole("alert")).textContent).toBe("That product is in no confirmed agreements file");
  expect((screen.getByLabelText("Select D1") as HTMLInputElement).checked).toBe(true);
});

test("ticking does not open the device, and another filter unticks", async () => {
  open();
  fireEvent.click(await screen.findByLabelText("Select D1"));
  expect(screen.queryByRole("dialog")).toBeNull();
  await bar();
  fireEvent.change(screen.getByLabelText("Outcome"), { target: { value: "unexplained" } });
  await waitFor(() => expect(screen.queryByRole("group", { name: "Set by hand" })).toBeNull());
});

test("the Set by hand filter works on what is loaded and is not sent to the API", async () => {
  const api = open("&mark=product:SFM");
  expect(await screen.findByText("1 device found")).toBeTruthy();
  expect(screen.getByRole("row", { name: /D2.*SFM · Other/ })).toBeTruthy();
  expect(api.calls[0]!.query).not.toContain("mark");
  fireEvent.change(screen.getAllByLabelText("Set by hand").find((e) => e.tagName === "SELECT")!, { target: { value: "none" } });
  expect(await screen.findByText("2 devices found")).toBeTruthy();
  expect(screen.queryByText("D2")).toBeNull();
});

test("those who do not work cases see what was set but no tick boxes", async () => {
  open("", ["runs:read"]);
  expect(await screen.findByText("SFM · Other")).toBeTruthy();
  expect(screen.queryAllByRole("checkbox")).toEqual([]);
  expect(screen.queryByRole("button", { name: /Select all/ })).toBeNull();
});

test("the drawer says when AX has another product", () => {
  fakeApi();
  const shown = (ax: string[]) => {
    render(<DeviceDrawer device={device("D9", { ax_products: ax, mark: { ...mark("WITH U CAR", null), by: "Anna", note: "By phone" } })} onClose={() => {}} />);
    const text = screen.getByRole("region", { name: "Set by hand" }).textContent;
    cleanup();
    return text;
  };
  expect(shown(["SFM"])).toContain("AX has another product: SFM");
  expect(shown(["with u  car"])).not.toContain("another product");
  expect(shown([])).toMatch(/WITH U CAR · Anna.*By phone/);
});
