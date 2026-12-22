import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";
import { initI18n } from "./index";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("the sign-in screen in Greek shows Greek labels", async () => {
  fakeApi({ "GET /api/v1/auth/me": { status: 401 } });
  initI18n("el");
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Σύνδεση" })).toBeTruthy();
  expect(screen.getByLabelText("Κωδικός πρόσβασης")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Σύνδεση" })).toBeTruthy();
});

// Screen text in English that must not survive in a Greek render. Data the server sends (role
// names, setting descriptions, e-mails) is not screen text and stays as sent.
const ENGLISH = ["Sign in", "Sign out", "Password", "Users", "Roles", "Settings", "Audit log", "Save",
  "Cancel", "Loading", "Administration", "Dashboards", "Details", "Manage", "Add a user", "Older",
  "Deactivate", "Before", "After"];

/** Every visible word plus the accessible names and placeholders, which textContent misses. */
function shownText(): string {
  const attributes = [...document.body.querySelectorAll("[aria-label],[placeholder]")].flatMap((el) => [
    el.getAttribute("aria-label") ?? "", el.getAttribute("placeholder") ?? "",
  ]);
  return [document.body.textContent ?? "", ...attributes].join("\n");
}

function expectNoEnglish() {
  const text = shownText();
  for (const word of ENGLISH) expect(text, `"${word}" is still in English`).not.toContain(word);
}

const ADMIN_DATA = {
  "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
  "GET /api/v1/auth/me": { status: 200, body: ME_ADMIN },
  "GET /api/v1/users": { status: 200, body: [
    { id: 7, email: "a@example.test", display_name: "Άννα", is_active: true, roles: ["analyst"] },
  ] },
  "GET /api/v1/roles": { status: 200, body: [{ code: "analyst", name: "Αναλυτής", permissions: ["x:y"] }] },
  "GET /api/v1/permissions": { status: 200, body: [{ code: "x:y", description: "Δοκιμή" }] },
  "GET /api/v1/settings": { status: 200, body: [
    { key: "session_ttl_minutes", description: "Διάρκεια", value: 60, minimum: 5, maximum: 600,
      decimals: 0, etag: '"1"' },
  ] },
  "GET /api/v1/audit-log": { status: 200, body: { items: [
    { id: 42, at: "2026-12-05T10:15:30Z", actor_id: 1, action: "user.update", entity: "user",
      entity_id: "7", before: null, after: null, ip: null, user_agent: null },
  ], next_cursor: "c" } },
};

test.each(["users", "roles", "settings", "audit"])("the %s page in Greek has no English screen text",
  async (page) => {
    window.history.replaceState(null, "", `/#/admin/${page}`);
    fakeApi(ADMIN_DATA);
    initI18n("el");
    render(<App />);
    await screen.findByRole("heading", { level: 2 });
    await waitFor(() => expect(screen.queryByText(/Φόρτωση/)).toBeNull());
    if (page === "users") {
      fireEvent.click(screen.getByRole("button", { name: "Διαχείριση: Άννα" }));
      fireEvent.click(screen.getByRole("button", { name: "Απενεργοποίηση" }));
    }
    if (page === "audit") fireEvent.click(screen.getByRole("button", { name: "Λεπτομέρειες της εγγραφής 42" }));
    expectNoEnglish();
    window.history.replaceState(null, "", "/");
  });

test("the sign-in steps in Greek have no English screen text", async () => {
  fakeApi({ "GET /api/v1/auth/me": { status: 401 } });
  initI18n("el");
  render(<App />);
  await screen.findByRole("heading", { name: "Σύνδεση" });
  expectNoEnglish();
  cleanup();

  for (const mfa of ["code_required", "enrolment_required"]) {
    fakeApi({ "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, mfa } } });
    render(<App />);
    await screen.findByRole("heading");
    expectNoEnglish();
    cleanup();
  }

  window.history.replaceState(null, "", "/set-password#token=abc");
  render(<App />);
  await screen.findByRole("heading");
  expectNoEnglish();
  window.history.replaceState(null, "", "/");
});
