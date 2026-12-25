import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { MonthBar } from "./MonthBar";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const OPENER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "periods:create"] };
const READER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read"] };

const MONTHS = [
  { period: "2026-10", status: "locked" },
  { period: "2026-12", status: "locked" },
  { period: "2026-11", status: "in_review" },
];

function withMonths(body: unknown, status = 200) {
  return fakeApi({ "GET /api/v1/periods": { status, body } });
}

test("months are listed newest first with their status in words", async () => {
  withMonths(MONTHS);
  render(<MonthBar me={READER} onMonth={() => undefined} />);
  await screen.findByLabelText("Month");
  expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
    "December 2026 (locked)", "November 2026 (in review)", "October 2026 (locked)",
  ]);
});

test("the default is the newest month that is not locked, put in the address without a history entry", async () => {
  window.history.replaceState(null, "", "/#/imports");
  withMonths(MONTHS);
  const onMonth = vi.fn();
  const entries = window.history.length;
  render(<MonthBar me={READER} onMonth={onMonth} />);
  await waitFor(() => expect(window.location.hash).toBe("#/imports?period=2026-11"));
  await waitFor(() => expect(onMonth).toHaveBeenLastCalledWith({ period: "2026-11", status: "in_review" }));
  expect(window.history.length).toBe(entries);
});

test("when every month is locked the default is the newest", async () => {
  window.history.replaceState(null, "", "/#/imports");
  withMonths([{ period: "2026-10", status: "locked" }, { period: "2026-11", status: "locked" }]);
  render(<MonthBar me={READER} onMonth={() => undefined} />);
  await waitFor(() => expect(window.location.hash).toBe("#/imports?period=2026-11"));
});

test("a listed month in the address is kept, and choosing another changes it", async () => {
  window.history.replaceState(null, "", "/#/imports?period=2026-10");
  withMonths(MONTHS);
  const onMonth = vi.fn();
  render(<MonthBar me={READER} onMonth={onMonth} />);
  const select = (await screen.findByLabelText("Month")) as HTMLSelectElement;
  expect(select.value).toBe("2026-10");
  await waitFor(() => expect(onMonth).toHaveBeenLastCalledWith({ period: "2026-10", status: "locked" }));

  fireEvent.change(select, { target: { value: "2026-12" } });
  expect(window.location.hash).toBe("#/imports?period=2026-12");
});

test("with no month open there is a note, and the open form for someone who may open one", async () => {
  withMonths([]);
  const onMonth = vi.fn();
  render(<MonthBar me={OPENER} onMonth={onMonth} />);
  expect(await screen.findByText("No month is open yet")).toBeTruthy();
  expect(screen.getByLabelText("Open a month")).toBeTruthy();
  expect(onMonth).toHaveBeenLastCalledWith(null);
});

test("someone who may not open months gets no open form", async () => {
  withMonths(MONTHS);
  render(<MonthBar me={READER} onMonth={() => undefined} />);
  await screen.findByLabelText("Month");
  expect(screen.queryByLabelText("Open a month")).toBeNull();
});

test("the open form suggests the month after the newest, and opening it selects it", async () => {
  window.history.replaceState(null, "", "/#/imports");
  const api = withMonths(MONTHS);
  api.replies["POST /api/v1/periods"] = { status: 201, body: { period: "2027-01", status: "open" } };
  render(<MonthBar me={OPENER} onMonth={() => undefined} />);

  const input = (await screen.findByLabelText("Open a month")) as HTMLInputElement;
  expect(input.value).toBe("2027-01");
  api.replies["GET /api/v1/periods"] = { status: 200, body: [...MONTHS, { period: "2027-01", status: "open" }] };
  fireEvent.click(screen.getByRole("button", { name: "Open" }));

  await waitFor(() => expect(window.location.hash).toBe("#/imports?period=2027-01"));
  expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ period: "2027-01" });
  expect(((await screen.findByLabelText("Month")) as HTMLSelectElement).value).toBe("2027-01");
});

test("a refused open shows the server's reason", async () => {
  const api = withMonths(MONTHS);
  api.replies["POST /api/v1/periods"] = { status: 409, body: { title: "Period 2027-01 is already open", status: 409 } };
  render(<MonthBar me={OPENER} onMonth={() => undefined} />);
  await screen.findByLabelText("Open a month");
  fireEvent.click(screen.getByRole("button", { name: "Open" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Period 2027-01 is already open");
});

test("a failed list shows a short error", async () => {
  withMonths(undefined, 500);
  render(<MonthBar me={READER} onMonth={() => undefined} />);
  expect((await screen.findByRole("alert")).textContent).toBe("The months could not be loaded");
});
