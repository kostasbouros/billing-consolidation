import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { ME_ADMIN, fakeApi } from "../testing/fakeApi";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const MUST_ENROL = {
  "GET /api/v1/health/ready": { status: 200, body: { status: "ready" } },
  "GET /api/v1/auth/me": { status: 200, body: { ...ME_ADMIN, mfa: "enrolment_required" } },
  "POST /api/v1/auth/totp/enroll": {
    status: 200,
    body: {
      secret: "JBSWY3DPEHPK3PXP",
      otpauth_uri: "otpauth://totp/Portal:admin%40example.test?secret=JBSWY3DPEHPK3PXP&issuer=Portal",
    },
  },
};
const CODES = ["AAAAA-BBBBB", "CCCCC-DDDDD"];

async function startEnrolment() {
  await screen.findByRole("heading", { name: "Set up two-factor sign-in" });
  fireEvent.click(screen.getByRole("button", { name: "Show my setup key" }));
  await screen.findByText("JBSWY3DPEHPK3PXP");
}

function confirm(code: string) {
  fireEvent.change(screen.getByLabelText("Code from your authenticator"), { target: { value: code } });
  fireEvent.submit(screen.getByRole("button", { name: "Confirm" }));
}

test("an administrator without an authenticator must set one up before the app opens", async () => {
  fakeApi(MUST_ENROL);
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Set up two-factor sign-in" })).toBeTruthy();
  expect(screen.queryByRole("navigation")).toBeNull();
});

test("the setup key is shown with a link for the authenticator app", async () => {
  fakeApi(MUST_ENROL);
  render(<App />);

  await startEnrolment();

  const link = screen.getByRole("link", { name: "Open in my authenticator app" });
  expect(link.getAttribute("href")).toBe(MUST_ENROL["POST /api/v1/auth/totp/enroll"].body.otpauth_uri);
});

test("a correct first code shows the recovery codes once, then the app opens", async () => {
  const api = fakeApi(MUST_ENROL);
  api.replies["POST /api/v1/auth/totp/confirm"] = { status: 200, body: { recovery_codes: CODES } };
  render(<App />);
  await startEnrolment();
  api.replies["GET /api/v1/auth/me"] = { status: 200, body: ME_ADMIN };

  confirm("123456");

  const list = await screen.findByRole("list", { name: "Recovery codes" });
  expect(list.textContent).toContain("AAAAA-BBBBB");
  expect(list.textContent).toContain("CCCCC-DDDDD");
  expect(screen.queryByRole("navigation")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "I have saved these codes" }));
  expect(await screen.findByRole("navigation")).toBeTruthy();
  expect(screen.queryByText("AAAAA-BBBBB")).toBeNull();
  expect(api.calls).toContainEqual({
    method: "POST", path: "/api/v1/auth/totp/confirm", query: "", body: { code: "123456" },
  });
});

test("a wrong first code says so and keeps the setup key on screen", async () => {
  const api = fakeApi(MUST_ENROL);
  api.replies["POST /api/v1/auth/totp/confirm"] = { status: 400, body: { title: "Wrong code" } };
  render(<App />);
  await startEnrolment();

  confirm("000000");

  expect((await screen.findByRole("alert")).textContent).toBe(
    "That code is wrong. Check the clock on your phone, then try the newest code.",
  );
  expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeTruthy();
});

test("a server without the encryption key says what is missing", async () => {
  const api = fakeApi(MUST_ENROL);
  api.replies["POST /api/v1/auth/totp/enroll"] = { status: 503, body: { title: "Not configured" } };
  render(<App />);
  await screen.findByRole("heading", { name: "Set up two-factor sign-in" });

  fireEvent.click(screen.getByRole("button", { name: "Show my setup key" }));

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Two-factor sign-in is not configured on this server. Ask whoever runs it to set TOTP_ENCRYPTION_KEY.",
  );
});
