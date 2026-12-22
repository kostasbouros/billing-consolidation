import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { fakeApi } from "../testing/fakeApi";

const TOKEN = "tok_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefg";

beforeEach(() => {
  window.history.replaceState(null, "", `/set-password#token=${TOKEN}`);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function choose(password: string, again = password) {
  fireEvent.change(screen.getByLabelText("New password"), { target: { value: password } });
  fireEvent.change(screen.getByLabelText("New password again"), { target: { value: again } });
  fireEvent.submit(screen.getByRole("button", { name: "Set password" }));
}

test("a reset link opens the set-password form without asking anyone to sign in", async () => {
  const api = fakeApi();
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Choose a password" })).toBeTruthy();
  expect(api.calls.map((c) => c.path)).not.toContain("/api/v1/auth/me");
});

test("the token leaves the address bar as soon as the page has read it", async () => {
  fakeApi();
  render(<App />);
  await screen.findByRole("heading", { name: "Choose a password" });

  expect(window.location.hash).toBe("");
  expect(window.location.href).not.toContain(TOKEN);
});

test("a new password is sent with the token, then the page offers sign-in", async () => {
  const api = fakeApi({ "POST /api/v1/auth/password/reset": { status: 204 } });
  render(<App />);
  await screen.findByRole("heading", { name: "Choose a password" });

  choose("correct horse battery");

  expect(await screen.findByText("Your password is set.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Sign in" }).getAttribute("href")).toBe("/");
  expect(api.calls).toContainEqual({
    method: "POST",
    path: "/api/v1/auth/password/reset",
    query: "",
    body: { token: TOKEN, new_password: "correct horse battery" },
  });
});

test("two different passwords are refused before anything is sent", async () => {
  const api = fakeApi();
  render(<App />);
  await screen.findByRole("heading", { name: "Choose a password" });

  choose("correct horse battery", "correct horse batterY");

  expect((await screen.findByRole("alert")).textContent).toBe("The two passwords are not the same");
  expect(api.calls.some((c) => c.path === "/api/v1/auth/password/reset")).toBe(false);
});

test("a used or expired link says to ask for a new one", async () => {
  fakeApi({ "POST /api/v1/auth/password/reset": { status: 400, body: { title: "Link wrong" } } });
  render(<App />);
  await screen.findByRole("heading", { name: "Choose a password" });

  choose("correct horse battery");

  expect((await screen.findByRole("alert")).textContent).toBe(
    "This link is wrong, already used or expired. Ask an administrator for a new one.",
  );
});

test("a link without a token says so instead of showing the form", async () => {
  window.history.replaceState(null, "", "/set-password");
  fakeApi();
  render(<App />);

  expect((await screen.findByRole("alert")).textContent).toBe(
    "This link is incomplete. Open the whole link you were sent, or ask for a new one.",
  );
  expect(screen.queryByLabelText("New password")).toBeNull();
});

test("the password fields say the minimum length", async () => {
  fakeApi();
  render(<App />);
  await screen.findByRole("heading", { name: "Choose a password" });

  expect(screen.getByLabelText("New password").getAttribute("minlength")).toBe("12");
  expect(screen.getByText("At least 12 characters, and not your e-mail address.")).toBeTruthy();
});
