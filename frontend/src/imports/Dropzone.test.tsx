import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Dropzone } from "./Dropzone";
import type { UploadOutcome } from "./upload";

afterEach(cleanup);

const file = (name: string) => new File(["x"], name);

function choose(...files: File[]) {
  const input = screen.getByLabelText(/Drop the month's files here/);
  fireEvent.change(input, { target: { files } });
}

function rowOf(name: string): HTMLElement {
  return screen.getByRole("row", { name: new RegExp(name.replace(".", "\\.")) });
}

test("chosen files are listed before sending, and only a CSV asks for its business line", () => {
  render(<Dropzone period="2026-11" locked={false} upload={vi.fn()} onUploaded={vi.fn()} />);
  choose(file("invoice.xlsx"), file("ax.csv"));

  expect(within(rowOf("invoice.xlsx")).queryByRole("combobox")).toBeNull();
  const line = within(rowOf("ax.csv")).getByLabelText("Business line of ax.csv") as HTMLSelectElement;
  expect([...line.options].map((o) => o.textContent)).toEqual(["Not an AX file", "41 monitoring", "49 subscriptions"]);
  expect(line.value).toBe("");
  expect(screen.getByRole("button", { name: "Send 2 files" })).toBeTruthy();
});

test("each file is sent on its own with its business line, the month and its own key", async () => {
  const upload = vi.fn(async (): Promise<UploadOutcome> => ({ ok: true, batchId: 30 + upload.mock.calls.length }));
  const onUploaded = vi.fn();
  render(<Dropzone period="2026-11" locked={false} upload={upload} onUploaded={onUploaded} />);
  choose(file("invoice.xlsx"), file("ax.csv"));
  fireEvent.change(screen.getByLabelText("Business line of ax.csv"), { target: { value: "49" } });
  fireEvent.click(screen.getByRole("button", { name: "Send 2 files" }));

  await waitFor(() => expect(onUploaded).toHaveBeenCalledTimes(2));
  const [first, second] = upload.mock.calls as unknown as [[File, string, string | null, string], [File, string, string | null, string]];
  expect([first[0].name, first[1], first[2]]).toEqual(["invoice.xlsx", "2026-11", null]);
  expect([second[0].name, second[1], second[2]]).toEqual(["ax.csv", "2026-11", "49"]);
  expect(first[3]).not.toBe(second[3]);
  expect(onUploaded).toHaveBeenCalledWith(31);
  expect(onUploaded).toHaveBeenCalledWith(32);
});

test("a refused file shows the server's reason and the other still goes", async () => {
  const upload = vi.fn(async (f: File): Promise<UploadOutcome> =>
    f.name === "invoice.xlsx" ? { ok: false, message: "invoice.xlsx was already imported" } : { ok: true, batchId: 40 });
  const onUploaded = vi.fn();
  render(<Dropzone period="2026-11" locked={false} upload={upload} onUploaded={onUploaded} />);
  choose(file("invoice.xlsx"), file("units.xlsx"));
  fireEvent.click(screen.getByRole("button", { name: "Send 2 files" }));

  expect(await within(rowOf("invoice.xlsx")).findByText("invoice.xlsx was already imported")).toBeTruthy();
  await waitFor(() => expect(onUploaded).toHaveBeenCalledWith(40));
  expect(within(rowOf("units.xlsx")).getByText("Sent")).toBeTruthy();
});

test("an .xls is refused before sending", () => {
  const upload = vi.fn();
  render(<Dropzone period="2026-11" locked={false} upload={upload} onUploaded={vi.fn()} />);
  choose(file("old.xls"));
  expect(within(rowOf("old.xls")).getByText("Only .xlsx and .csv files can be imported (save an .xls as .xlsx)")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /Send/ })).toBeNull();
  expect(upload).not.toHaveBeenCalled();
});

test("dropped files are listed like chosen ones", () => {
  render(<Dropzone period="2026-11" locked={false} upload={vi.fn()} onUploaded={vi.fn()} />);
  const zone = screen.getByLabelText(/Drop the month's files here/).closest("label")!;
  fireEvent.dragOver(zone, { dataTransfer: { files: [] } });
  fireEvent.drop(zone, { dataTransfer: { files: [file("units.xlsx")] } });
  expect(rowOf("units.xlsx")).toBeTruthy();
});

test("a file can be taken off the list before sending", () => {
  render(<Dropzone period="2026-11" locked={false} upload={vi.fn()} onUploaded={vi.fn()} />);
  choose(file("invoice.xlsx"), file("units.xlsx"));
  fireEvent.click(screen.getByRole("button", { name: "Remove invoice.xlsx" }));
  expect(screen.queryByRole("row", { name: /invoice\.xlsx/ })).toBeNull();
  expect(screen.getByRole("button", { name: "Send 1 file" })).toBeTruthy();
});

test("a file the API could not receive can be sent again with the same key", async () => {
  let reachable = false;
  const upload = vi.fn(async (): Promise<UploadOutcome> => (reachable ? { ok: true, batchId: 50 } : { ok: false, message: null }));
  render(<Dropzone period="2026-11" locked={false} upload={upload} onUploaded={vi.fn()} />);
  choose(file("units.xlsx"));
  fireEvent.click(screen.getByRole("button", { name: "Send 1 file" }));
  expect(await within(rowOf("units.xlsx")).findByText("Cannot reach the API, try again")).toBeTruthy();

  reachable = true;
  fireEvent.click(screen.getByRole("button", { name: "Send 1 file" }));
  expect(await within(rowOf("units.xlsx")).findByText("Sent")).toBeTruthy();
  const keys = (upload.mock.calls as unknown as [File, string, string | null, string][]).map((c) => c[3]);
  expect(keys[0]).toBe(keys[1]);
});

test("a locked month offers no dropzone and says why", () => {
  render(<Dropzone period="2026-11" locked upload={vi.fn()} onUploaded={vi.fn()} />);
  expect(screen.queryByLabelText(/Drop the month's files here/)).toBeNull();
  expect(screen.getByText("This month is locked; files can't be added")).toBeTruthy();
});

test("a sent file shows what the caller renders for its import", async () => {
  render(<Dropzone period="2026-11" locked={false} upload={async () => ({ ok: true, batchId: 61 })}
    onUploaded={vi.fn()} sent={(id) => <span>import {id}</span>} />);
  choose(file("units.xlsx"));
  fireEvent.click(screen.getByRole("button", { name: "Send 1 file" }));
  expect(await within(rowOf("units.xlsx")).findByText("import 61")).toBeTruthy();
});

test("a refused file tells the screen, so it can read the month again (it may have been locked)", async () => {
  const onRefused = vi.fn();
  render(<Dropzone period="2026-11" locked={false} onUploaded={vi.fn()} onRefused={onRefused}
    upload={async () => ({ ok: false, message: "Period 2026-11 is locked" })} />);
  choose(file("units.xlsx"));
  fireEvent.click(screen.getByRole("button", { name: "Send 1 file" }));
  await waitFor(() => expect(onRefused).toHaveBeenCalledOnce());
});

const DISTRIBUTORS = [{ id: 1, name: "Kenya", region: null, removed: false }, { id: 2, name: "Brinks", region: null, removed: true }];

test("each file goes with the distributor chosen for it, and an AX CSV with none", async () => {
  const upload = vi.fn(async (): Promise<UploadOutcome> => ({ ok: true, batchId: 70 + upload.mock.calls.length }));
  const onUploaded = vi.fn();
  render(<Dropzone period="2026-11" locked={false} upload={upload} onUploaded={onUploaded} distributors={DISTRIBUTORS} />);
  choose(file("kenya.xlsx"), file("units.xlsx"), file("ax.csv"));

  const choice = screen.getByLabelText<HTMLSelectElement>("Distributor of kenya.xlsx (not for AX files)");
  expect([...choice.options].map((o) => o.textContent)).toEqual(["No distributor", "Kenya"]); // not the removed one
  fireEvent.change(choice, { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Distributor of ax.csv (not for AX files)"), { target: { value: "1" } });
  fireEvent.change(screen.getByLabelText("Business line of ax.csv"), { target: { value: "41" } });
  expect(screen.queryByLabelText("Distributor of ax.csv (not for AX files)")).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Send 3 files" }));
  await waitFor(() => expect(onUploaded).toHaveBeenCalledTimes(3));
  expect((upload.mock.calls as unknown as unknown[][]).map((c) => c[4])).toEqual([1, null, null]);
});

test("without any distributor on the list there is no choice", () => {
  render(<Dropzone period="2026-11" locked={false} upload={vi.fn()} onUploaded={vi.fn()} distributors={[DISTRIBUTORS[1]!]} />);
  choose(file("kenya.xlsx"));
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("a sent file no longer shows what was chosen: the month's files say what counts", async () => {
  render(<Dropzone period="2026-11" locked={false} upload={async () => ({ ok: true, batchId: 80 })} onUploaded={vi.fn()} distributors={DISTRIBUTORS} />);
  choose(file("ax.xlsx"));
  fireEvent.change(screen.getByLabelText("Distributor of ax.xlsx (not for AX files)"), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Send 1 file" }));
  expect(await screen.findByText("Sent")).toBeTruthy();
  expect(screen.queryByText("Kenya")).toBeNull();
  expect(screen.queryByRole("columnheader", { name: "Distributor" })).toBeNull();
});
