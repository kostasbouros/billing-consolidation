import { expect, type APIRequestContext, type Page } from "@playwright/test";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { totp } from "./totp";

export type Account = { email: string; password: string; name: string };
export type Accounts = Record<"billing" | "analyst" | "viewer" | "operations", Account>;

const ROLES = { billing: "billing_manager", analyst: "analyst", viewer: "viewer", operations: "operations" } as const;
const NAMES = { billing: "E2E Billing manager", analyst: "E2E Analyst", viewer: "E2E Viewer", operations: "E2E Operations" } as const;
// The Administrator's authenticator secret, kept for a second run on the same stack. Git-ignored.
const SECRET_FILE = "e2e/.state/admin-totp.txt";
// The last time step whose code was used: the portal refuses a step it already accepted.
const STEP_FILE = "e2e/.state/admin-totp-step.txt";

/** A code from a step newer than any used before, waiting for the next 30 s step if need be. */
export async function freshAdminCode(secret?: string): Promise<string> {
  const key = secret ?? (await readFile(SECRET_FILE, "utf8").catch(() => "")).trim();
  expect(key, `no ${SECRET_FILE}: start from a fresh stack (docker compose down -v)`).not.toBe("");
  const last = Number((await readFile(STEP_FILE, "utf8").catch(() => "-1")).trim());
  let step = Math.floor(Date.now() / 30000);
  if (step <= last) {
    await new Promise((r) => setTimeout(r, (last + 1) * 30000 - Date.now() + 500));
    step = Math.floor(Date.now() / 30000);
  }
  await mkdir("e2e/.state", { recursive: true });
  await writeFile(STEP_FILE, String(step));
  return totp(key, step * 30);
}

function env(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} must be set for the e2e (the seeded Administrator)`);
  return value;
}

function password(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(18));
  return `E2e-${[...bytes].map((b) => b.toString(16).padStart(2, "0")).join("")}`;
}

/** Signs the seeded Administrator in on `request`, setting up two-factor sign-in the first time;
 * returns the CSRF token for writes. */
async function signInAdmin(request: APIRequestContext): Promise<string> {
  const login = await request.post("/api/v1/auth/login", { data: { email: env("ADMIN_EMAIL"), password: env("ADMIN_PASSWORD") } });
  expect(login.status(), "the seeded Administrator signs in").toBe(204);
  const me = await (await request.get("/api/v1/auth/me")).json();
  const headers = { "X-CSRF-Token": me.csrf_token as string };
  if (me.mfa === "enrolment_required") {
    const enrol = await request.post("/api/v1/auth/totp/enroll", { headers });
    expect(enrol.status()).toBe(200);
    const { secret } = await enrol.json();
    await mkdir("e2e/.state", { recursive: true });
    await writeFile(SECRET_FILE, secret);
    const confirm = await request.post("/api/v1/auth/totp/confirm", { headers, data: { code: await freshAdminCode(secret) } });
    expect(confirm.status(), "the first code is accepted").toBe(200);
  } else if (me.mfa === "code_required") {
    const verify = await request.post("/api/v1/auth/totp/verify", { headers, data: { code: await freshAdminCode() } });
    expect(verify.status(), "the code is accepted").toBe(204);
  }
  const after = await (await request.get("/api/v1/auth/me")).json();
  expect(after.mfa).toBe("ok");
  return after.csrf_token as string;
}

/** The four e2e users, made (or given new passwords) by the Administrator through the API. */
export async function setUpUsers(request: APIRequestContext): Promise<Accounts> {
  const csrf = await signInAdmin(request);
  const headers = { "X-CSRF-Token": csrf };
  const listed: { id: number; email: string }[] = await (await request.get("/api/v1/users", { headers })).json();
  const out = {} as Accounts;
  for (const who of Object.keys(ROLES) as (keyof typeof ROLES)[]) {
    const email = `e2e-${who}@example.test`;
    let id = listed.find((u) => u.email === email)?.id;
    if (id === undefined) {
      const made = await request.post("/api/v1/users", { headers, data: { email, display_name: NAMES[who], roles: [ROLES[who]] } });
      expect(made.status(), `create ${who}`).toBe(201);
      id = (await made.json()).id as number;
    }
    const link = await request.post(`/api/v1/users/${id}/reset-link`, { headers });
    expect(link.status(), `reset link for ${who}`).toBe(200);
    const token = new URL((await link.json()).url).hash.replace(/^#token=/, "");
    const secret = password();
    const set = await request.post("/api/v1/auth/password/reset", { headers, data: { token, new_password: secret } });
    expect(set.status(), `set ${who}'s password`).toBe(204);
    out[who] = { email, password: secret, name: NAMES[who] };
  }
  await request.post("/api/v1/auth/logout", { headers });
  return out;
}

/** Signs in through the page, in English (the app's default is Greek). */
export async function signIn(page: Page, who: Account): Promise<void> {
  await page.addInitScript(() => localStorage.setItem("portal.lang", "en"));
  await page.goto("/");
  await page.getByLabel("Email").fill(who.email);
  await page.getByLabel("Password").fill(who.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator("details.usermenu summary")).toHaveText(who.name);
}

/** Signs the seeded Administrator in through the page, with a fresh authenticator code. */
export async function signInAdministrator(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem("portal.lang", "en"));
  await page.goto("/");
  await page.getByLabel("Email").fill(env("ADMIN_EMAIL"));
  await page.getByLabel("Password").fill(env("ADMIN_PASSWORD"));
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("Code from your authenticator, or a recovery code").fill(await freshAdminCode());
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.locator("details.usermenu summary")).toBeVisible();
}
