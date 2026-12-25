import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { ListDownload, asTsv } from "./ListDownload";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

type Row = { key: string; n: number };
const COLUMNS = [
  { key: "key", label: "Device", value: (r: Row) => r.key },
  { key: "n", label: "Gap", value: (r: Row) => r.n, numeric: true },
];
const ROWS = [{ key: "D1", n: -2 }, { key: "D2", n: 3 }];
const me = (...permissions: string[]) => ({ ...ME_ADMIN, permissions });
const show = (more: object = {}, permissions = ["lists:export"]) => render(
  <ListDownload me={me(...permissions)} runId={12} list="unmatched" filters={{ company: "~pkea" }} columns={COLUMNS} rows={ROWS} ready {...more} />);

test("a Viewer gets neither button", () => {
  fakeApi();
  show({}, ["runs:read"]);
  expect(screen.queryByRole("button")).toBeNull();
});

test("Copy puts the rows on screen on the clipboard, with their headers", async () => {
  fakeApi();
  const writeText = vi.fn(async () => undefined);
  vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
  show();
  fireEvent.click(screen.getByRole("button", { name: "Copy" }));
  expect(await screen.findByText("2 rows copied.")).toBeTruthy();
  expect(writeText).toHaveBeenCalledWith("Device\tGap\nD1\t-2\nD2\t3");
});

test("a pasted cell stays one cell and never runs as a formula", () => {
  expect(asTsv(COLUMNS, [{ key: "=1+1\tx\ny", n: 1 }])).toBe("Device\tGap\n'=1+1 x y\t1");
});

test("Excel asks for the list with the screen's filters and offers the file", async () => {
  const api = fakeApi({
    "POST /api/v1/runs/12/list-exports": { status: 202, body: { export_id: 5 } },
    "GET /api/v1/exports/5": { status: 200, body: { id: 5, status: "succeeded", file_name: "unmatched_2026-11.xlsx", rows: 2, error: null } },
  });
  show();
  fireEvent.click(screen.getByRole("button", { name: "Download Excel" }));
  const link = await screen.findByRole("link", { name: /unmatched_2026-11\.xlsx \(2 rows\)/ });
  expect(link.getAttribute("href")).toBe("/api/v1/exports/5/download");
  expect(api.calls[0]!.body).toEqual({ list: "unmatched", filters: { company: "~pkea" } });
});

test("blank filters are sent as a list", async () => {
  const api = fakeApi({ "POST /api/v1/runs/12/list-exports": { status: 409, body: { title: "x" } } });
  show({ list: "invoiced", filters: { region: "greece", blank: "product,service" } });
  fireEvent.click(screen.getByRole("button", { name: "Download Excel" }));
  await waitFor(() => expect(api.calls[0]!.body).toEqual({ list: "invoiced", filters: { region: "greece", blank: ["product", "service"] } }));
});

test("a refusal is said", async () => {
  fakeApi({ "POST /api/v1/runs/12/list-exports": { status: 409, body: { title: "The run has no results" } } });
  show();
  fireEvent.click(screen.getByRole("button", { name: "Download Excel" }));
  await waitFor(() => expect(screen.getByText(/refused/)).toBeTruthy());
});

test("Excel waits while a text filter narrows the screen, or rows are still loading", () => {
  fakeApi();
  show({ narrowed: true });
  expect((screen.getByRole("button", { name: "Download Excel" }) as HTMLButtonElement).disabled).toBe(true);
  expect((screen.getByRole("button", { name: "Copy" }) as HTMLButtonElement).disabled).toBe(false);
  cleanup();
  show({ ready: false });
  expect((screen.getByRole("button", { name: "Copy" }) as HTMLButtonElement).disabled).toBe(true);
});

test("columns of the files are sent apart from the other filters", async () => {
  const api = fakeApi({ "POST /api/v1/runs/12/list-exports": { status: 409, body: { title: "x" } } });
  show({ list: "invoiced", filters: { region: "greece", "unit.make": "BMW", "ax.service_start.year": "2024", blank: "ax.sector" } });
  fireEvent.click(screen.getByRole("button", { name: "Download Excel" }));
  await waitFor(() => expect(api.calls[0]!.body).toEqual({ list: "invoiced",
    filters: { region: "greece", fields: { "unit.make": "BMW", "ax.service_start.year": "2024" }, blank: ["ax.sector"] } }));
});
