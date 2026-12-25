import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { ValuePicker } from "./ValuePicker";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const URL = "POST /api/v1/runs/12/filter-values";
const values = (list: [string, string, number][], extra = {}) => ({ status: 200, body: {
  values: list.map(([key, label, devices]) => ({ key, label, devices })), more: false, blank: 0, ...extra } });
const show = (props: Record<string, unknown> = {}) => {
  const onPick = vi.fn();
  render(<ValuePicker dimension="customer" run={12} value={null} blank={false} onPick={onPick} {...props} />);
  return onPick;
};

test("values are picked by name, with their devices, and searched on the server", async () => {
  const api = fakeApi({ [URL]: values([["C1", "Πελάτης Α", 44], ["C2", "Πελάτης Β", 3]]) });
  const onPick = show();
  expect(api.calls).toHaveLength(0); // nothing is asked until it is opened
  fireEvent.click(screen.getByRole("button", { name: "Customer: Any" }));
  expect((await screen.findAllByRole("listitem")).map((l) => l.textContent)).toEqual(["Πελάτης Α44", "Πελάτης Β3"]);
  fireEvent.change(screen.getByLabelText("Search: Customer"), { target: { value: "πελατης β" } });
  await waitFor(() => expect(api.calls.at(-1)!.body).toEqual({ dimension: "customer", search: "πελατης β" }));
  fireEvent.click(screen.getByRole("button", { name: /Πελάτης Β/ }));
  expect(onPick).toHaveBeenCalledWith("C2", false);
  expect(screen.queryByRole("list")).toBeNull();
});

test("devices with no value can be picked where the filter allows it", async () => {
  fakeApi({ [URL]: values([["FMC130", "FMC130", 9]], { blank: 7 }) });
  const onPick = show({ dimension: "product", allowBlank: true });
  fireEvent.click(screen.getByRole("button", { name: "Product: Any" }));
  fireEvent.click(await screen.findByRole("button", { name: /\(blank\)/ }));
  expect(onPick).toHaveBeenCalledWith(null, true);
  cleanup();
  show({ dimension: "product" });
  fireEvent.click(screen.getByRole("button", { name: "Product: Any" }));
  await screen.findByRole("button", { name: /FMC130/ });
  expect(screen.queryByRole("button", { name: /\(blank\)/ })).toBeNull();
});

test("a saved value shows its name; one that is not in this month stays and says so", async () => {
  fakeApi({ [URL]: values([["C1", "Πελάτης Α", 44]]) });
  const onPick = show({ value: "C1" });
  expect(await screen.findByRole("button", { name: "Customer: Πελάτης Α" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Clear: Customer" }));
  expect(onPick).toHaveBeenCalledWith(null, false);
  cleanup();
  show({ value: "C9" });
  expect(await screen.findByRole("button", { name: "Customer: C9 (not in this month)" })).toBeTruthy();
});

test("a list that is cut short says so; so does one that finds nothing or fails", async () => {
  const api = fakeApi({ [URL]: values([["C1", "A", 4]], { more: true }) });
  show();
  fireEvent.click(screen.getByRole("button", { name: "Customer: Any" }));
  expect(await screen.findByText("The first 50. Type to find others.")).toBeTruthy();
  api.replies[URL] = values([]);
  fireEvent.change(screen.getByLabelText("Search: Customer"), { target: { value: "zz" } });
  expect(await screen.findByText("Nothing found")).toBeTruthy();
  api.replies[URL] = { status: 500 };
  fireEvent.change(screen.getByLabelText("Search: Customer"), { target: { value: "zzz" } });
  expect(await screen.findByText("The values could not load.")).toBeTruthy();
});

test("Esc closes the list and not the panel around it", async () => {
  fakeApi({ [URL]: values([["C1", "A", 4]]) });
  const outside = vi.fn();
  document.addEventListener("keydown", outside);
  show();
  const open = screen.getByRole("button", { name: "Customer: Any" });
  fireEvent.click(open);
  fireEvent.keyDown(screen.getByLabelText("Search: Customer"), { key: "Escape" });
  expect(screen.queryByLabelText("Search: Customer")).toBeNull();
  expect(outside).not.toHaveBeenCalled();
  expect(document.activeElement).toBe(open);
  document.removeEventListener("keydown", outside);
});

test("a column of the files is looked up for what the widget counts", async () => {
  const api = fakeApi({ [URL]: values([["Cosmote", "Cosmote", 90]]) });
  const onPick = show({ dimension: "ax.network_provider", measure: "connections" });
  fireEvent.click(screen.getByRole("button", { name: "Network provider: Any" }));
  fireEvent.click(await screen.findByRole("button", { name: /Cosmote/ }));
  expect(api.calls[0]!.body).toEqual({ dimension: "ax.network_provider", search: "", measure: "connections" });
  expect(onPick).toHaveBeenCalledWith("Cosmote", false);
});
