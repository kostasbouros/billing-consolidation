import { expect, test, type Page } from "@playwright/test";
import { expectAccessible } from "./support/axe";
import { setUpUsers, signIn, type Accounts } from "./support/users";

// The dashboard builder (ADR 0012), on a stack with DASHBOARD_BUILDER=true and the month that
// acceptance.spec.ts published. Everything after opening Dashboards is done with the keyboard.
const UNEXPLAINED = 22; // backend/tests/fixtures/EXPECTED.md

let users: Accounts;

test.beforeAll(async ({ request }) => {
  users = await setUpUsers(request);
});

/** Presses Tab until the control with this name has focus: it must be reachable without a mouse. */
async function tabTo(page: Page, name: string | RegExp, role: "button" | "combobox" | "link" | "textbox" = "button") {
  const target = page.getByRole(role, { name, exact: typeof name === "string" }).first();
  await expect(target).toBeVisible();
  for (let i = 0; i < 150; i += 1) {
    if (await target.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error(`Tab does not reach ${String(name)}`);
}
async function press(page: Page, name: string | RegExp) {
  await tabTo(page, name);
  await page.keyboard.press("Enter");
}

test("a user builds 'Unexplained by product' with the keyboard, saves it, and its number opens its devices", async ({ page }) => {
  await signIn(page, users.analyst);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Dashboards" }).click();

  await press(page, "New dashboard");
  await expect(page.getByLabel("Name of the new dashboard")).toBeFocused();
  await page.keyboard.type("Built by keyboard");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Built by keyboard" })).toBeVisible();

  await press(page, "Edit");
  await press(page, "Add widget");
  await expect(page.getByRole("dialog", { name: "Add widget" })).toBeVisible();
  await expectAccessible(page, "the widget gallery");
  await press(page, "Build your own");
  await expect(page.getByRole("dialog", { name: "Settings of Unexplained" })).toBeVisible();
  await tabTo(page, "Split by", "combobox");
  await page.keyboard.type("Product"); // choosing from a list by its first letters
  await expect(page.getByRole("table", { name: "Unexplained by product" })).toBeVisible();
  await expectAccessible(page, "the settings panel beside a live widget");

  await press(page, "Customer: Any");
  await page.keyboard.type("5426");
  await expect(page.getByRole("list", { name: "Customer" }).getByRole("listitem")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog", { name: "Settings of Unexplained by product" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Settings of Unexplained by product" })).toBeFocused();

  await press(page, "Save");
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
  await page.reload();
  const widget = page.getByRole("region", { name: "Unexplained by product" });
  await expect(widget.locator(".kpi-value")).toHaveText(String(UNEXPLAINED));
  const parts = await widget.getByRole("table").getByRole("cell").allTextContents();
  expect(parts.reduce((sum, n) => sum + Number(n), 0), "the parts add up to the number").toBe(UNEXPLAINED);
  await expectAccessible(page, "a dashboard with a built widget");

  await press(page, "Edit");
  await press(page, "Remove Unexplained by product");
  const asked = page.waitForEvent("dialog").then((d) => d.dismiss());
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Customers" }).click();
  await asked;
  await press(page, "Undo");
  await expect(widget).toBeVisible();
  await press(page, "Cancel");

  await tabTo(page, `View these ${UNEXPLAINED} devices`, "link");
  await page.keyboard.press("Enter");
  await expect(page.getByText(`${UNEXPLAINED} devices loaded`)).toBeVisible();
});

test("a widget over several months opens each month's own devices", async ({ page }) => {
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Months");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Months" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  await page.getByRole("button", { name: "Unexplained by product · Last 6 months" }).click();
  // Only November is published, so it is the only month.
  const table = page.getByRole("table", { name: "Unexplained by product · Last 6 months" });
  await expect(table.getByRole("columnheader")).toHaveCount(2);
  await expectAccessible(page, "a widget over several months");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
  await table.getByRole("link", { name: `Total, November 2026: ${UNEXPLAINED}` }).click();
  await expect(page.getByText(`${UNEXPLAINED} devices loaded`)).toBeVisible();
});

test("growth of connections by product, over months and years", async ({ page }) => {
  const CONNECTIONS = 146; // backend/tests/fixtures/EXPECTED.md
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Growth");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Growth" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  const name = "Connections by product · Last 12 months · Last 2 years · Growth or loss";
  await page.getByRole("button", { name }).click();
  // Only November is loaded: its connections, 2026 as far as November, and nothing to compare with.
  const table = page.getByRole("table", { name });
  await expect(table.getByRole("columnheader")).toHaveText([/Product/, /November 2026/, /2026, to November 2026/]);
  await expect(table.getByRole("row", { name: /^Total/ }).getByRole("cell")).toHaveText([`${CONNECTIONS}—`, `${CONNECTIONS}—`]);
  await expect(page.getByText(/The confirmed agreements file of December 2025 is enough/)).toBeVisible();
  await expectAccessible(page, "growth over months and years");
  await tabTo(page, `Settings of ${name}`);
  await page.keyboard.press("Enter");
  await page.getByLabel("Order").selectOption("Largest fall first");
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0); // dimmed while it is counted again
  await expectAccessible(page, "the settings of growth");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
});

test("a split by a column of the files counts by hand, and a part opens exactly its devices", async ({ page }) => {
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Columns");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Columns" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  await page.getByRole("button", { name: "Build your own" }).click();
  await page.getByLabel("What to count").selectOption("td_devices");
  await page.getByLabel("Split by").selectOption({ label: "Network provider" });
  const table = page.getByRole("table", { name: "3DT invoiced devices by “Network provider”" });
  // backend/tests/fixtures/EXPECTED.md, "Splits by a column of the files"
  await expect(table.getByRole("row")).toHaveText([/Network provider/, /^VODAFONE G64$/, /^VODAFONE10$/, /^COSMOTE7$/, /^\(blank\)76$/]);
  await page.getByLabel("Filter by another column").selectOption({ label: "Vehicle make" });
  await expect(page.getByRole("button", { name: "Vehicle make: Any" })).toBeVisible();
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
  await expectAccessible(page, "the settings with columns of the files");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();

  await table.getByRole("link", { name: "(blank)" }).click();
  await expect(page.getByText("76 devices loaded")).toBeVisible();
  await page.goBack();
  await table.getByRole("link", { name: "COSMOTE" }).click();
  await expect(page.getByText("7 devices loaded", { exact: true })).toBeVisible();
  await expectAccessible(page, "devices filtered by a column of the files");
  await page.getByRole("button", { name: /Network provider: COSMOTE/ }).click();
  await expect(page.getByText("157 devices loaded")).toBeVisible();
});

test("widgets proposed by the AI are checked, chosen and added", async ({ page }) => {
  // The answer is a stand-in: the test stack has no AI, and a test never spends money.
  await page.route("**/api/v1/dashboard-measures", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), ai: true } });
  });
  await page.route("**/api/v1/dashboard-proposals", (route) => route.fulfill({ status: 202, json: { id: 1 } }));
  await page.route("**/api/v1/dashboard-proposals/1", (route) => route.fulfill({ json: {
    status: "ready", error: null, left_out: 0,
    widgets: [
      { type: "measure", version: 1, config: { measure: "unexplained", break_down_by: "product", months: 6 }, names: [], why: "Unexplained devices by product, month by month." },
      { type: "measure", version: 1, config: { measure: "unexplained" }, why: "The unexplained devices of ALPHA.",
        names: [{ dimension: "customer", text: "ALPHA", key: null, more: false, options: [{ key: "A1", label: "ALPHA SA", devices: 3 }, { key: "A2", label: "ALPHA LTD", devices: 1 }] }] },
    ],
    refused: [{ type: "measure", measure: "open_cases", reason: "breakdown_not_allowed" }],
    not_possible: [{ what: "Revenue of ALPHA", why: "The portal has no euro amounts." }],
  } }));
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Asked");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Asked" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await press(page, "Add widget");
  await press(page, "Ask the AI");
  await expect(page.getByLabel("What do you want to see?")).toBeFocused();
  await page.keyboard.type("Unexplained devices of ALPHA for the last 6 months, and by product");
  await expectAccessible(page, "asking the AI");
  await press(page, "Ask");
  await expect(page.getByRole("list", { name: "Proposed widgets" }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("checkbox", { name: "Unexplained", exact: true })).toBeDisabled();
  await expectAccessible(page, "a proposal of the AI");
  await press(page, "Add 1 widget to the dashboard");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Unexplained by product · Last 6 months" })
    .getByRole("link", { name: `Total, November 2026: ${UNEXPLAINED}` })).toBeVisible();
});

test("a widget is dragged, resized by its corner, moved by the arrow keys, and opened with a click", async ({ page }) => {
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Arranged");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Arranged" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  for (const name of ["Unexplained", "Match %"]) {
    await page.getByRole("button", { name: "Add widget" }).click();
    await page.getByRole("list", { name: "Ready-made" }).getByRole("button", { name, exact: true }).click();
  }
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const widget = page.getByRole("region", { name: "Unexplained", exact: true });
  await expect(widget.locator(".kpi-value")).toBeVisible();
  // A small card is wide enough for its whole name, and its number is not pushed out of sight.
  expect((await widget.locator(".edit-tools-name").boundingBox())!.height).toBeLessThan(30);
  const card = (await widget.boundingBox())!;
  const number = (await widget.locator(".kpi-value").boundingBox())!;
  expect(number.y + number.height).toBeLessThanOrEqual(card.y + card.height);
  const box = async () => (await widget.boundingBox())!;
  const drag = async (x: number, y: number, dx: number, dy: number) => {
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + dx, y + dy, { steps: 12 });
    await page.mouse.up();
  };

  const start = await box();
  await drag(start.x + 60, start.y + 80, start.width * 2.2, 0);
  await expect.poll(async () => (await box()).x).toBeGreaterThan(start.x + start.width * 1.5);
  await expect(page.getByRole("dialog"), "a drag is not a click").toHaveCount(0);

  const moved = await box();
  await drag(moved.x + moved.width - 5, moved.y + moved.height - 5, start.width / 2, 100);
  await expect.poll(async () => (await box()).height).toBeGreaterThan(moved.height + 50);
  expect((await box()).width).toBeGreaterThan(moved.width + 40);

  const sized = await box();
  await widget.focus();
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press("ArrowLeft"); // focus stays on the widget
  await page.keyboard.press("Shift+ArrowUp");
  await expect.poll(async () => (await box()).x).toBeLessThan(sized.x - 100);
  await expect.poll(async () => (await box()).height).toBeLessThan(sized.height - 30);
  await expectAccessible(page, "a dashboard being arranged");

  const now = await box();
  await page.mouse.click(now.x + now.width / 2, now.y + now.height - 40);
  await expect(page.getByRole("dialog", { name: "Settings of Unexplained" })).toBeVisible();
  await page.keyboard.press("Escape");

  // Keys faster than the grid answers, as when a key is held down: every press counts.
  await page.waitForTimeout(400); // the size is animated
  const before = await box();
  await widget.evaluate((el) => new Promise<void>((done) => {
    let left = 12;
    const press = () => {
      el.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", shiftKey: true, bubbles: true, cancelable: true }));
      if (--left) setTimeout(press, 0);
      else done();
    };
    press();
  }));
  await expect.poll(async () => Math.round((await box()).height - before.height)).toBe(12 * 50);
});

test("on a phone the settings fill the page and it does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Phone");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Phone" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  await page.getByRole("button", { name: "Unexplained by customer" }).click();
  const panel = page.getByRole("dialog", { name: "Settings of Unexplained by customer" });
  await expect(panel).toBeVisible();
  expect((await panel.boundingBox())!.width).toBeGreaterThan(380);
  await expectAccessible(page, "the settings on a phone");
  await panel.getByRole("button", { name: "Close" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("table", { name: "Unexplained by customer" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test("on a phone a table of many months scrolls inside its widget, not the page", async ({ page }) => {
  const months = Array.from({ length: 12 }, (_, i) => ({ period: `2026-${String(i + 1).padStart(2, "0")}`, year: null, run_id: null,
    value: 19000, count: null, compared_with: null, change: 156, percent: 1.3 }));
  const each = <T,>(value: T) => months.map(() => value);
  // A stand-in answer: the test stack has one month.
  await page.route("**/widget-data", (route) => {
    const { widgets } = route.request().postDataJSON() as { widgets: { id: string }[] };
    return route.fulfill({ json: { results: widgets.map((w) => ({ id: w.id, status: "ok", data: {
      value: 19000, better: "higher", chart: "table", months, rows_not_shown: 0, parts_add_up: false, opens: { list: null, filters: {}, blank: [], count: null },
      table: [{ key: "SFM", label: "SFM", kind: "value", counts: each(11770), changes: each(156), percents: each(1.3) }] } })) } });
  });
  await signIn(page, users.analyst);
  await page.goto("/#/dashboards");
  await page.getByRole("button", { name: "New dashboard" }).click();
  await page.getByLabel("Name of the new dashboard").fill("Wide");
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Wide" })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByRole("button", { name: "Add widget" }).click();
  await page.getByRole("button", { name: /^Connections by product/ }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.getByRole("table", { name: /^Connections by product/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
