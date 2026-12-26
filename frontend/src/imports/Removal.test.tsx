import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { initI18n } from "../i18n";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { ImportsScreen } from "./ImportsScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  initI18n("en");
  window.history.replaceState(null, "", "/");
});

const MANAGER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "periods:create", "imports:delete", "periods:delete", "runs:read"] };
const READER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "runs:read"] };
const file = (id: number, name: string) => ({
  id, period: "2026-10", status: "ready", source_type: "unit_listing", original_filename: name, size_bytes: 1,
  sha256: "s", ax_entity: null, distributor_id: null, sheet_names: null, header_row: null, detected_period: null, snapshot_at: null,
  row_count: 100, rejected_count: 0, uploaded_by: 1, uploaded_at: "2026-11-01T08:00:00Z", confirmed_by: null,
  confirmed_at: null, superseded_by: null, column_match: null,
});
const USED = { files: 1, runs: 2, exports: 1, cases: 34, unpublished: ["2026-10"], trends: ["2026-10"] };
const UNUSED = { files: 1, runs: 0, exports: 0, cases: 0, unpublished: [], trends: [] };

function october(impact: object = USED, status = 200) {
  window.history.replaceState(null, "", "/#/imports?period=2026-10");
  return fakeApi({
    "GET /api/v1/periods": { status: 200, body: [{ period: "2026-10", status: "open" }, { period: "2026-09", status: "open" }] },
    "GET /api/v1/imports": { status: 200, body: { items: [file(31, "units_oct.xlsx")], next_cursor: null } },
    "GET /api/v1/runs": { status: 200, body: { items: [{ id: 5, status: "published" }], next_cursor: null } },
    "GET /api/v1/imports/31/removal": { status, body: impact },
    "DELETE /api/v1/imports/31": { status, body: impact },
    "GET /api/v1/periods/2026-10/removal": { status, body: { ...impact, files: 3 } },
    "DELETE /api/v1/periods/2026-10": { status, body: { ...impact, files: 3 } },
  });
}
const removeFile = async () => fireEvent.click(await screen.findByRole("button", { name: "Remove units_oct.xlsx" }));
const sent = (api: ReturnType<typeof fakeApi>) => api.calls.filter((c) => c.method === "DELETE").map((c) => c.path);

test("removing a file first says what goes, what stays and that it can't be undone", async () => {
  const api = october();
  render(<ImportsScreen me={MANAGER} />);
  await removeFile();
  const ask = await screen.findByRole("group", { name: "Remove units_oct.xlsx?" });
  expect(await within(ask).findByText("This also removes 2 runs that used it.")).toBeTruthy();
  expect(within(ask).getByText("1 exported file is removed.")).toBeTruthy();
  expect(within(ask).getByText("October 2026 will have no published results until you run it again.")).toBeTruthy();
  expect(within(ask).getByText("34 review cases stay and wait for new data.")).toBeTruthy();
  expect(within(ask).getByText("This can't be undone.")).toBeTruthy();
  expect(sent(api)).toEqual([]);

  fireEvent.click(within(ask).getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("group", { name: "Remove units_oct.xlsx?" })).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "Remove units_oct.xlsx" }));
  expect(sent(api)).toEqual([]);
});

test("a file nothing used says only that it can't be undone", async () => {
  october(UNUSED);
  render(<ImportsScreen me={MANAGER} />);
  await removeFile();
  const ask = await screen.findByRole("group", { name: "Remove units_oct.xlsx?" });
  expect(await within(ask).findByText("No run used this file.")).toBeTruthy();
  expect(within(ask).queryByText(/review case|published|exported/)).toBeNull();
});

test("after removing, the files and the month's runs are read again and the result is said", async () => {
  const api = october();
  render(<ImportsScreen me={MANAGER} />);
  expect(await screen.findByText("Run #5 is published")).toBeTruthy();
  await removeFile();
  const ask = await screen.findByRole("group", { name: "Remove units_oct.xlsx?" });
  api.replies["GET /api/v1/imports"] = { status: 200, body: { items: [], next_cursor: null } };
  api.replies["GET /api/v1/runs"] = { status: 200, body: { items: [], next_cursor: null } };
  await within(ask).findByText("This can't be undone.");
  fireEvent.click(within(ask).getByRole("button", { name: "Remove" }));

  expect(await screen.findByText("units_oct.xlsx was removed.")).toBeTruthy();
  expect(await screen.findByText("No files for this month yet")).toBeTruthy();
  expect(await screen.findByText("No run of this month yet")).toBeTruthy();
  expect(sent(api)).toEqual(["/api/v1/imports/31"]);
});

test("a refusal shows the server's reason and nothing to press but Cancel", async () => {
  october({ title: "Period 2026-10 is locked; an Administrator must unlock it first" }, 409);
  render(<ImportsScreen me={MANAGER} />);
  await removeFile();
  const ask = await screen.findByRole("group", { name: "Remove units_oct.xlsx?" });
  expect((await within(ask).findByRole("alert")).textContent).toContain("is locked");
  expect(within(ask).queryByRole("button", { name: "Remove" })).toBeNull();
});

test("a refusal that comes only on removing leaves the file listed", async () => {
  const api = october();
  api.replies["DELETE /api/v1/imports/31"] = { status: 409, body: { title: "A run of this month is still at work." } };
  render(<ImportsScreen me={MANAGER} />);
  await removeFile();
  const ask = await screen.findByRole("group", { name: "Remove units_oct.xlsx?" });
  await within(ask).findByText("This can't be undone.");
  fireEvent.click(within(ask).getByRole("button", { name: "Remove" }));
  expect((await within(ask).findByRole("alert")).textContent).toContain("still at work");
  expect(screen.getByRole("button", { name: "Remove units_oct.xlsx" })).toBeTruthy();
});

test("a month is deleted only after its own number is typed", async () => {
  const api = october();
  render(<ImportsScreen me={MANAGER} />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete month" }));
  const ask = await screen.findByRole("group", { name: "Delete October 2026?" });
  expect(await within(ask).findByText("3 files, 2 runs and 1 exported file are removed.")).toBeTruthy();
  expect(within(ask).getByText("The month's figures leave the trend chart.")).toBeTruthy();
  expect(within(ask).getByText("34 review cases stay and wait for new data.")).toBeTruthy();
  const button = within(ask).getByRole("button", { name: "Delete" }) as HTMLButtonElement;
  const typed = within(ask).getByLabelText("Type 2026-10 to delete it");
  expect(button.disabled).toBe(true);
  fireEvent.change(typed, { target: { value: "2026-09" } });
  expect(button.disabled).toBe(true);
  fireEvent.change(typed, { target: { value: " 2026-10 " } });
  expect(button.disabled).toBe(false);

  api.replies["GET /api/v1/periods"] = { status: 200, body: [{ period: "2026-09", status: "open" }] };
  fireEvent.click(button);
  expect(await screen.findByText("October 2026 was deleted.")).toBeTruthy();
  await waitFor(() => expect(window.location.hash).toBe("#/imports?period=2026-09"));
  expect(sent(api)).toEqual(["/api/v1/periods/2026-10"]);
});

test("deleting the only month leaves an empty screen that still says what happened", async () => {
  const api = october(UNUSED);
  render(<ImportsScreen me={MANAGER} />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete month" }));
  fireEvent.change(await screen.findByLabelText("Type 2026-10 to delete it"), { target: { value: "2026-10" } });
  api.replies["GET /api/v1/periods"] = { status: 200, body: [] };
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(await screen.findByText("No month is open yet")).toBeTruthy();
  expect(screen.getByText("October 2026 was deleted.")).toBeTruthy();
  await waitFor(() => expect(screen.queryByText("The month's files")).toBeNull());
});

test("someone who may not remove sees neither button", async () => {
  october();
  render(<ImportsScreen me={READER} />);
  await screen.findByRole("button", { name: "Issues of units_oct.xlsx" });
  expect(screen.queryByRole("button", { name: /Remove|Delete/ })).toBeNull();
});

test("the question reads as Greek", async () => {
  october();
  initI18n("el");
  render(<ImportsScreen me={MANAGER} />);
  fireEvent.click(await screen.findByRole("button", { name: "Αφαίρεση του units_oct.xlsx" }));
  const ask = await screen.findByRole("group", { name: "Αφαίρεση του units_oct.xlsx;" });
  expect(await within(ask).findByText("Αφαιρούνται και 2 εκτελέσεις που το χρησιμοποίησαν.")).toBeTruthy();
  expect(within(ask).getByText("Δεν μπορεί να αναιρεθεί.")).toBeTruthy();
});
