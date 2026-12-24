import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { addTexts, initI18n } from "../i18n";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const SIGNED_OUT = { "GET /api/v1/auth/me": { status: 401, body: { title: "Not signed in" } } };

test("a locked sign-in says when to try again", async () => {
  const api = fakeApi(SIGNED_OUT);
  api.replies["POST /api/v1/auth/login"] = { status: 429, headers: { "Retry-After": "61" } };
  render(<App />);
  await screen.findByRole("heading", { name: "Sign in" });

  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@b.test" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "pw" } });
  fireEvent.submit(screen.getByRole("button", { name: "Sign in" }));

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Too many attempts. Try again in 2 minutes.",
  );
});

// Keyboard only: every control is a native, focusable element in reading order, and Enter in
// a field submits because the form has a real submit button.
test.each([
  ["/", "Sign in", ["Email", "Password"], "Sign in"],
  ["/set-password#token=abc", "Choose a password", ["New password", "New password again"],
    "Set password"],
])("%s can be used with the keyboard alone", async (path, heading, fields, submit) => {
  window.history.replaceState(null, "", path);
  fakeApi(SIGNED_OUT);
  render(<App />);
  await screen.findByRole("heading", { name: heading });

  const form = screen.getByRole("button", { name: submit }).closest("form");
  expect(form).not.toBeNull();
  const order = Array.from(form!.querySelectorAll("input, button"));
  const inputs = fields.map((f) => screen.getByLabelText(f));
  expect(order.slice(0, inputs.length)).toEqual(inputs);
  expect(order[inputs.length]?.getAttribute("type")).toBe("submit");
  for (const element of order) expect(element.getAttribute("tabindex")).toBeNull();
});

// The language can be chosen before signing in, on every screen shown before the portal.
test.each([
  ["/", SIGNED_OUT, "Sign in", "Σύνδεση"],
  ["/set-password#token=abc", SIGNED_OUT, "Choose a password", "Επιλογή κωδικού πρόσβασης"],
  ["/", { "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, mfa: "code_required" } } },
    "Two-factor sign-in", "Σύνδεση δύο βημάτων"],
])("%s offers the language before sign-in", async (path, replies, english, greek) => {
  window.history.replaceState(null, "", path);
  fakeApi(replies);
  render(<App />);
  await screen.findByRole("heading", { name: english });

  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "el" } });

  expect(screen.getByRole("heading", { name: greek })).toBeTruthy();
  expect(localStorage.getItem("portal.lang")).toBe("el");
  expect(document.documentElement.lang).toBe("el");
});

test("a language an Administrator added can be chosen before signing in", async () => {
  initI18n("en");
  addTexts({ ro: { "auth.signIn": "Autentificare" } });
  window.history.replaceState(null, "", "/");
  fakeApi(SIGNED_OUT);
  render(<App />);
  await screen.findByRole("heading", { name: "Sign in" });

  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "ro" } });

  expect(screen.getByRole("option", { name: "Română" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Autentificare" })).toBeTruthy();
});
