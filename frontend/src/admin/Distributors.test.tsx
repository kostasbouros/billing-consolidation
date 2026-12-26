import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { fakeApi } from "../testing/fakeApi";
import { Distributors } from "./Distributors";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LIST = "GET /api/v1/distributors";
const KENYA = { id: 1, name: "Kenya", removed: false };
const BRINKS = { id: 2, name: "Brinks", removed: true };

function shown() {
  return fakeApi({ [LIST]: { status: 200, body: [BRINKS, KENYA] } });
}

test("an empty list says what to do", async () => {
  fakeApi({ [LIST]: { status: 200, body: [] } });
  render(<Distributors />);
  expect(await screen.findByText("No distributors yet. Add the first one below.")).toBeTruthy();
});

test("a list that does not load says so", async () => {
  fakeApi({ [LIST]: { status: 500 } });
  render(<Distributors />);
  expect((await screen.findByRole("alert")).textContent).toBe("The distributors could not be loaded. Reload to try again.");
});

test("a new distributor is sent and the list is read again", async () => {
  const api = shown();
  api.replies["POST /api/v1/distributors"] = { status: 201, body: { id: 3, name: "Papua New Guinea", removed: false } };
  render(<Distributors />);
  const name = await screen.findByLabelText<HTMLInputElement>("New distributor");
  fireEvent.change(name, { target: { value: "Papua New Guinea" } });
  api.replies[LIST] = { status: 200, body: [BRINKS, KENYA, { id: 3, name: "Papua New Guinea", removed: false }] };
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  expect(await screen.findByRole("row", { name: /Papua New Guinea/ })).toBeTruthy();
  expect(name.value).toBe("");
  expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Papua New Guinea" });
});

test("a name in use shows the server's reason and keeps what was typed", async () => {
  const api = shown();
  api.replies["POST /api/v1/distributors"] = { status: 409, body: { title: "Another distributor has this name", status: 409 } };
  render(<Distributors />);
  const name = await screen.findByLabelText<HTMLInputElement>("New distributor");
  fireEvent.change(name, { target: { value: "kenya" } });
  fireEvent.click(screen.getByRole("button", { name: "Add" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Another distributor has this name");
  expect(name.value).toBe("kenya");
});

test("a distributor is renamed in its row", async () => {
  const api = shown();
  api.replies["PATCH /api/v1/distributors/1"] = { status: 200, body: { ...KENYA, name: "G4S Kenya" } };
  render(<Distributors />);
  fireEvent.click(await screen.findByRole("button", { name: "Rename Kenya" }));
  fireEvent.change(screen.getByLabelText("New name of Kenya"), { target: { value: "G4S Kenya" } });
  api.replies[LIST] = { status: 200, body: [{ ...KENYA, name: "G4S Kenya" }] };
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  expect(await screen.findByRole("button", { name: "Rename G4S Kenya" })).toBeTruthy();
  expect(api.calls.find((c) => c.method === "PATCH")?.body).toEqual({ name: "G4S Kenya" });
});

test("removing asks first, and Cancel removes nothing", async () => {
  const api = shown();
  api.replies["DELETE /api/v1/distributors/1"] = { status: 200, body: { kept: false } };
  render(<Distributors />);
  fireEvent.click(await screen.findByRole("button", { name: "Remove Kenya" }));
  fireEvent.click(within(screen.getByRole("group", { name: "Remove Kenya?" })).getByRole("button", { name: "Cancel" }));
  expect(api.calls.filter((c) => c.method === "DELETE")).toEqual([]);

  fireEvent.click(screen.getByRole("button", { name: "Remove Kenya" }));
  api.replies[LIST] = { status: 200, body: [BRINKS] };
  fireEvent.click(within(screen.getByRole("group", { name: "Remove Kenya?" })).getByRole("button", { name: "Remove" }));
  await waitFor(() => expect(screen.queryByRole("row", { name: /Kenya/ })).toBeNull());
  expect(api.calls.filter((c) => c.method === "DELETE").map((c) => c.path)).toEqual(["/api/v1/distributors/1"]);
});

test("a removed one is marked, and can only be brought back", async () => {
  const api = shown();
  api.replies["POST /api/v1/distributors"] = { status: 201, body: { ...BRINKS, removed: false } };
  render(<Distributors />);
  expect(await screen.findByRole("row", { name: /^Brinks \(removed\)/ })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Rename Brinks" })).toBeNull();
  api.replies[LIST] = { status: 200, body: [{ ...BRINKS, removed: false }, KENYA] };
  fireEvent.click(screen.getByRole("button", { name: "Bring back Brinks" }));
  expect(await screen.findByRole("button", { name: "Rename Brinks" })).toBeTruthy();
  expect(api.calls.find((c) => c.method === "POST")?.body).toEqual({ name: "Brinks" });
});
