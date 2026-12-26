import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import type { components } from "../api/schema";
import { initI18n } from "../i18n";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { ImportsScreen } from "./ImportsScreen";
import type { Batch } from "./useBatch";

type Page = components["schemas"]["ColumnsOut"];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  initI18n("en");
  window.history.replaceState(null, "", "/");
});

const ANALYST = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:create"] };
const VIEWER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read"] };
const batch = (status: string, more: Partial<Batch> = {}): Batch => ({
  id: 31, period: "2026-10", status, source_type: null, original_filename: "units.xlsx", size_bytes: 1, sha256: "s",
  ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null, row_count: null,
  rejected_count: null, uploaded_by: 1, uploaded_at: "2026-11-01T08:00:00Z", confirmed_by: null, confirmed_at: null,
  superseded_by: null, column_match: null, ...more,
});
const field = (name: string, header: string, required: boolean, heading: string | null, sure: "same" | "saved" | "check" | null, kind = "text") =>
  ({ field: name, header, kind, required, heading, sure });
const heading = (name: string, filled: number, examples: string[], warnings: Record<string, string> = {}) => ({ name, filled, examples, warnings });

const PAGE: Page = {
  file_name: "units.xlsx", source_type: "unit_listing", header_row: 4, header_rows: 15,
  needs_report_date: false, needs_ax_entity: false, ax_entity: null,
  headings: [
    heading("Device", 24521, ["356", "862"]), heading("Client", 24000, ["Acme"], { key: "repeated" }), heading("Unit Name", 5, ["ABC"]),
    heading("State", 9, ["Active"]), heading("Info", 9, ["P"]), heading("Seen", 9, ["01/10/2026"]),
  ],
  sources: [
    { source_type: "invoice_3dt", either: [], fields: [field("imei", "IMEI", true, "Device", "check", "key"), field("invoice", "Invoice", true, null, null)] },
    { source_type: "ax", either: [], fields: [field("serial", "SERIAL", true, null, null, "key")] },
    {
      source_type: "unit_listing", either: [["last_data_elapsed_days", "last_data_received"]],
      fields: [
        field("company", "Company", true, "Client", "check"), field("unit_name", "Unit Name", true, "Unit Name", "same"),
        field("identifier", "Identifier", true, "Device", "saved", "key"), field("status", "Status", true, null, null),
        field("product_info", "Product Info", true, "Info", "check"),
        field("last_data_received", "Last data received", false, "Seen", "check", "datetime_local"),
        field("last_data_elapsed_days", "Last Data Elapsed", false, null, null, "elapsed_days"), field("tags", "Tags", false, null, null),
      ],
    },
  ],
};

function october(items: Batch[], page: Page = PAGE, status = "open") {
  window.history.replaceState(null, "", "/#/imports?period=2026-10");
  return fakeApi({
    "GET /api/v1/periods": { status: 200, body: [{ period: "2026-10", status }] },
    "GET /api/v1/imports": { status: 200, body: { items, next_cursor: null } },
    "GET /api/v1/imports/31": { status: 200, body: items[0] },
    "GET /api/v1/imports/31/issues": { status: 200, body: { items: [{ id: 1, severity: "error", code: "unknown_source", message: "units.xlsx: match its columns", sheet: null, row: null, column: null }], next_cursor: null } },
    "GET /api/v1/imports/31/columns": { status: 200, body: page },
    "POST /api/v1/imports/31/columns": { status: 202, body: batch("uploaded") },
  });
}
async function opened(page: Page = PAGE) {
  const api = october([batch("needs_mapping")], page);
  render(<ImportsScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Match columns of units.xlsx" }));
  const form = await screen.findByRole("form", { name: "Match columns: units.xlsx" });
  return { api, form, load: () => within(form).getByRole("button", { name: "Load file" }) as HTMLButtonElement };
}
const pick = (form: HTMLElement, label: RegExp, value: string) => fireEvent.change(within(form).getByLabelText(label), { target: { value } });
const posted = (api: ReturnType<typeof fakeApi>) => api.calls.filter((c) => c.method === "POST").map((c) => c.body);

test("a file with unknown headings says it needs columns and why", async () => {
  await opened();
  expect(screen.getByRole("row", { name: /units\.xlsx .*Needs columns/ })).toBeTruthy();
  expect(await screen.findByText(/^Not a 3DT invoice, AX agreements or unit listing as it stands/)).toBeTruthy();
});

test("each required column shows the suggestion, how sure it is and examples; Load file waits for the last one", async () => {
  const { api, form, load } = await opened();
  expect((within(form).getByLabelText(/^Device ID/) as HTMLSelectElement).value).toBe("Device");
  const row = (name: RegExp) => within(form).getByLabelText(name).closest(".match-row") as HTMLElement;
  expect(within(row(/^Device ID/)).getByText("saved match")).toBeTruthy();
  expect(within(row(/^Device ID/)).getByText(/356, 862/)).toBeTruthy();
  expect(within(row(/^Device ID/)).getByText(/24\.521 rows filled/)).toBeTruthy();
  expect(within(row(/^Company/)).getByText("please check")).toBeTruthy();
  expect(within(row(/^Unit name/)).getByText("same name")).toBeTruthy();
  expect(within(row(/^Unit status/)).getByText("needed")).toBeTruthy();
  expect(load().disabled).toBe(true);

  pick(form, /^Unit status/, "State");
  expect(load().disabled).toBe(false);
  fireEvent.click(load());
  await waitFor(() => expect(posted(api)).toEqual([{
    source_type: "unit_listing", header_row: 4, report_date: null, ax_entity: null,
    columns: { company: "Client", unit_name: "Unit Name", identifier: "Device", status: "State", product_info: "Info", last_data_received: "Seen" },
  }]));
});

test("a column in use can't be chosen again", async () => {
  const { form } = await opened();
  const status = within(form).getByLabelText(/^Unit status/);
  const option = (name: string) => within(status).getByRole("option", { name }) as HTMLOptionElement;
  expect(option("Client").disabled).toBe(true);
  expect(option("State").disabled).toBe(false);
  pick(form, /^Company/, "");
  expect(option("Client").disabled).toBe(false);
});

test("one of the two last-data columns is enough, but one is needed", async () => {
  const { form, load } = await opened();
  pick(form, /^Unit status/, "State");
  pick(form, /^Last data received/, "");
  expect(load().disabled).toBe(true);
  pick(form, /^Days since last data/, "Seen");
  expect(load().disabled).toBe(false);
});

test("values that don't fit are warned about and don't block", async () => {
  const { form, load } = await opened();
  pick(form, /^Unit status/, "State");
  pick(form, /^Company/, "");
  pick(form, /^Device ID/, "Client");
  pick(form, /^Company/, "Device");
  expect(within(form).getByText("The same few values repeat; a device number is usually different on each row.")).toBeTruthy();
  expect(load().disabled).toBe(false);
});

test("optional columns stay folded with the number not found", async () => {
  const { form } = await opened();
  expect(within(form).getByText("Optional (1 not found)")).toBeTruthy();
});

test("another kind of file brings its own columns", async () => {
  const { form, load } = await opened();
  pick(form, /^This file is/, "invoice_3dt");
  expect((within(form).getByLabelText(/^Device ID/) as HTMLSelectElement).value).toBe("Device");
  expect(within(form).queryByLabelText(/^Unit status/)).toBeNull();
  expect(load().disabled).toBe(true);
});

test("another heading row asks the server again", async () => {
  const { api, form } = await opened();
  api.replies["GET /api/v1/imports/31/columns"] = { status: 200, body: { ...PAGE, header_row: 6 } };
  pick(form, /^Headings are in row/, "6");
  await waitFor(() => expect(api.calls.filter((c) => c.path.endsWith("/columns")).at(-1)?.query).toBe("?header_row=6"));
  await waitFor(() => expect((screen.getByLabelText(/^Headings are in row/) as HTMLSelectElement).value).toBe("6"));
});

test("a listing that doesn't give its date asks for it", async () => {
  const { api, form, load } = await opened({ ...PAGE, needs_report_date: true });
  pick(form, /^Unit status/, "State");
  expect(load().disabled).toBe(true);
  pick(form, /^Date and time of the report/, "2026-10-01T01:17");
  expect(load().disabled).toBe(false);
  fireEvent.click(load());
  await waitFor(() => expect(posted(api)[0]).toMatchObject({ report_date: "2026-10-01T01:17" }));
});

test("an AX csv asks for its business line", async () => {
  const ax = PAGE.sources.map((s) => (s.source_type === "ax" ? { ...s, fields: [field("serial", "SERIAL", true, "Device", "check", "key")] } : s));
  const { api, form, load } = await opened({ ...PAGE, source_type: "ax", needs_ax_entity: true, sources: ax });
  expect(load().disabled).toBe(true);
  pick(form, /^Business line/, "49");
  fireEvent.click(load());
  await waitFor(() => expect(posted(api)[0]).toMatchObject({ source_type: "ax", ax_entity: "49" }));
});

test("once sent the file is followed, and opens for review when it has loaded", async () => {
  const { api, form, load } = await opened();
  pick(form, /^Unit status/, "State");
  const loaded = batch("needs_review", { source_type: "unit_listing", row_count: 5, column_match: { how: "person", by: "Maria", at: "2026-11-02T08:00:00Z" } });
  api.replies["GET /api/v1/imports/31"] = { status: 200, body: loaded };
  api.replies["GET /api/v1/imports"] = { status: 200, body: { items: [loaded], next_cursor: null } };
  api.replies["GET /api/v1/imports/31/preview"] = { status: 200, body: { rows_read: 5, rows_rejected: 0, unique_devices: 5, blank_key_rows: 0, rows_per_sheet: { S: 5 }, issues_by_code: [], previous: null } };
  fireEvent.click(load());
  expect(await screen.findByText("Columns matched by Maria on 02/11/2026 10:00.")).toBeTruthy();
  expect(screen.queryByRole("form", { name: "Match columns: units.xlsx" })).toBeNull();

  // A wrong match can be corrected before confirming.
  fireEvent.click(screen.getByRole("button", { name: "Change columns" }));
  expect(await screen.findByRole("form", { name: "Match columns: units.xlsx" })).toBeTruthy();
});

test("the review says whose saved match read the file", async () => {
  const api = october([batch("needs_review", { source_type: "unit_listing", column_match: { how: "saved", by: "Maria", at: "2026-11-02T08:00:00Z" } })]);
  api.replies["GET /api/v1/imports/31/preview"] = { status: 200, body: { rows_read: 5, rows_rejected: 0, unique_devices: 5, blank_key_rows: 0, rows_per_sheet: { S: 5 }, issues_by_code: [], previous: null } };
  render(<ImportsScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Review units.xlsx" }));
  expect(await screen.findByText("Read with the columns Maria matched on 02/11/2026 10:00.")).toBeTruthy();
});

test("a refused match keeps the choices and says why", async () => {
  const { api, form, load } = await opened();
  pick(form, /^Unit status/, "State");
  api.replies["POST /api/v1/imports/31/columns"] = { status: 409, body: { title: "The period is locked" } };
  fireEvent.click(load());
  expect(await screen.findByText("The period is locked")).toBeTruthy();
  expect((within(form).getByLabelText(/^Unit status/) as HTMLSelectElement).value).toBe("State");
});

test("someone who may not upload, or a locked month, gets no button", async () => {
  october([batch("needs_mapping")]);
  const { unmount } = render(<ImportsScreen me={VIEWER} />);
  await screen.findByRole("button", { name: "Issues of units.xlsx" });
  expect(screen.queryByRole("button", { name: /Match columns/ })).toBeNull();
  unmount();
  october([batch("needs_mapping")], PAGE, "locked");
  render(<ImportsScreen me={ANALYST} />);
  await screen.findByRole("button", { name: "Issues of units.xlsx" });
  expect(screen.queryByRole("button", { name: /Match columns/ })).toBeNull();
});

test("the page reads as Greek", async () => {
  october([batch("needs_mapping")]);
  initI18n("el");
  render(<ImportsScreen me={ANALYST} />);
  fireEvent.click(await screen.findByRole("button", { name: "Αντιστοίχιση στηλών του units.xlsx" }));
  const form = await screen.findByRole("form", { name: "Αντιστοίχιση στηλών: units.xlsx" });
  expect(within(form).getByLabelText(/^Κωδικός συσκευής/)).toBeTruthy();
  expect(within(form).getByRole("button", { name: "Φόρτωση αρχείου" })).toBeTruthy();
});
