import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const OWES_CODE = {
  "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
  "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, mfa: "code_required" } },
};
const CODE_FIELD = "Code from your authenticator, or a recovery code";

async function enterCode(code: string) {
  await screen.findByRole("heading", { name: "Two-factor sign-in" });
  fireEvent.change(screen.getByLabelText(CODE_FIELD), { target: { value: code } });
  fireEvent.submit(screen.getByRole("button", { name: "Continue" }));
}

test("an administrator who still owes a code sees the code form, not the app", async () => {
  fakeApi(OWES_CODE);
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Two-factor sign-in" })).toBeTruthy();
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("a correct code is sent and then the app opens", async () => {
  const api = fakeApi(OWES_CODE);
  api.replies["POST /api/v1/auth/totp/verify"] = { status: 204 };
  render(<App />);
  await screen.findByRole("heading", { name: "Two-factor sign-in" });
  api.replies["GET /api/v1/auth/me"] = { status: 200, body: ME_ADMIN };

  await enterCode("123456");

  expect(await screen.findByRole("navigation")).toBeTruthy();
  expect(api.calls).toContainEqual({
    method: "POST", path: "/api/v1/auth/totp/verify", query: "", body: { code: "123456" },
  });
});

test("a wrong code says so and stays on the form", async () => {
  const api = fakeApi(OWES_CODE);
  api.replies["POST /api/v1/auth/totp/verify"] = { status: 401, body: { title: "Wrong code" } };
  render(<App />);

  await enterCode("000000");

  expect((await screen.findByRole("alert")).textContent).toBe("Wrong code, try again");
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("too many wrong codes says when to try again", async () => {
  const api = fakeApi(OWES_CODE);
  api.replies["POST /api/v1/auth/totp/verify"] = { status: 429, headers: { "Retry-After": "600" } };
  render(<App />);

  await enterCode("000000");

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Too many attempts. Try again in 10 minutes.",
  );
});

test("the code form offers a way out", async () => {
  const api = fakeApi(OWES_CODE);
  api.replies["POST /api/v1/auth/logout"] = { status: 204 };
  render(<App />);
  await screen.findByRole("heading", { name: "Two-factor sign-in" });

  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeTruthy();
});
