import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { PeriodPicker } from "./PeriodPicker";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const ANALYST = { ...ME_ADMIN, permissions: ["runs:read", "runs:create"] };
const VIEWER = { ...ME_ADMIN, permissions: ["runs:read"] };

const run = (id: number, period: string, status: string) => ({
  id, period, status, published_at: null, ax_batch_ids: [], td_batch_ids: [], unit_batch_id: null, unit_batch_ids: [],
  created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null,
  published_by: null, engine_version: "1", rule_set_id: null, integrity_ok: true,
  integrity_failures: null, totals: null,
});

const RUNS = [run(12, "2026-12", "succeeded"), run(11, "2026-11", "published"), run(8, "2026-10", "published")];

function withRuns(items: unknown[]) {
  return fakeApi({ "GET /api/v1/runs": { status: 200, body: { items, next_cursor: null } } });
}

test("the newest published month is chosen and put in the address", async () => {
  const api = withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);

  const select = (await screen.findByLabelText("Period")) as HTMLSelectElement;
  expect(select.selectedOptions[0]?.textContent).toBe("November 2026");
  await waitFor(() => expect(window.location.hash).toBe("#/dashboards?period=2026-11&run=11"));
  expect(api.calls[0]?.query).toBe("?limit=200");
});

test("an unpublished month is marked for someone who may see it", async () => {
  withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);
  await screen.findByLabelText("Period");
  expect(screen.getByRole("option", { name: "December 2026 (not published)" })).toBeTruthy();
});

test("someone who may not see unpublished runs is not offered them", async () => {
  withRuns(RUNS);
  render(<PeriodPicker me={VIEWER} />);
  await screen.findByLabelText("Period");
  expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["November 2026", "October 2026"]);
});

test("picking another month changes the address and keeps the screen and filters", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-11&run=11&region=Greece");
  withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);

  fireEvent.change(await screen.findByLabelText("Period"), { target: { value: "2026-10" } });
  expect(window.location.hash).toBe("#/devices?period=2026-10&run=8&region=Greece");
});

test("the month named in the address is kept", async () => {
  window.history.replaceState(null, "", "/#/trends?period=2026-10&run=8");
  withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);
  const select = (await screen.findByLabelText("Period")) as HTMLSelectElement;
  expect(select.value).toBe("2026-10");
  expect(window.location.hash).toBe("#/trends?period=2026-10&run=8");
});

test("a run in the address that is not in the user's list is replaced by the default", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-12&run=12");
  withRuns(RUNS);
  const entries = window.history.length;
  render(<PeriodPicker me={VIEWER} />);
  await screen.findByLabelText("Period");
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-11&run=11"));
  expect(window.history.length).toBe(entries);
});

test("with no runs there is a note and no list", async () => {
  withRuns([]);
  render(<PeriodPicker me={ANALYST} />);
  expect(await screen.findByText("No published results yet")).toBeTruthy();
  expect(screen.queryByLabelText("Period")).toBeNull();
});

test("a refused or failed request shows a short error", async () => {
  fakeApi({ "GET /api/v1/runs": { status: 403 } });
  render(<PeriodPicker me={ANALYST} />);
  expect((await screen.findByRole("alert")).textContent).toBe("The periods could not be loaded");
  cleanup();

  vi.stubGlobal("fetch", async () => { throw new TypeError("offline"); });
  render(<PeriodPicker me={ANALYST} />);
  expect((await screen.findByRole("alert")).textContent).toBe("The periods could not be loaded");
});

test("a link to a replaced run opens the same month's current run, not the newest month", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-10&run=6");
  withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-10&run=8"));
});

test("a link with only a month opens that month's run", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-10");
  withRuns(RUNS);
  render(<PeriodPicker me={ANALYST} />);
  await waitFor(() => expect(window.location.hash).toBe("#/devices?period=2026-10&run=8"));
});

test("with no runs to show, a month and run left in the address are taken out", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-12&run=12&region=Greece");
  withRuns([]);
  render(<PeriodPicker me={VIEWER} />);
  await screen.findByText("No published results yet");
  await waitFor(() => expect(window.location.hash).toBe("#/devices?region=Greece"));
});

test("when the runs cannot be loaded, a month and run left in the address are taken out", async () => {
  window.history.replaceState(null, "", "/#/devices?period=2026-12&run=12");
  fakeApi({ "GET /api/v1/runs": { status: 403 } });
  render(<PeriodPicker me={VIEWER} />);
  await screen.findByRole("alert");
  await waitFor(() => expect(window.location.hash).toBe("#/devices"));
});
