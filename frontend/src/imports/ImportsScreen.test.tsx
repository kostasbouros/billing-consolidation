import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { ImportsScreen } from "./ImportsScreen";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const UPLOADER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read", "imports:create"] };
const READER = { ...ME_ADMIN, permissions: ["imports:read", "periods:read"] };

function month(status = "open") {
  window.history.replaceState(null, "", "/#/imports?period=2026-11");
  return fakeApi({
    "GET /api/v1/periods": { status: 200, body: [{ period: "2026-11", status }] },
    "GET /api/v1/imports": { status: 200, body: { items: [], next_cursor: null } },
    "GET /api/v1/runs": { status: 200, body: { items: [], next_cursor: null } },
  });
}

test("someone who may add files gets the dropzone", async () => {
  month();
  render(<ImportsScreen me={UPLOADER} />);
  expect(await screen.findByLabelText(/Drop the month's files here/)).toBeTruthy();
});

test("someone without imports:create sees no dropzone", async () => {
  month();
  render(<ImportsScreen me={READER} />);
  await screen.findByLabelText("Month");
  expect(screen.queryByLabelText(/Drop the month's files here/)).toBeNull();
});

test("someone without imports:read gets no access", () => {
  render(<ImportsScreen me={{ ...ME_ADMIN, permissions: ["runs:read"] }} />);
  expect(screen.getByRole("heading", { name: "No access" })).toBeTruthy();
});
