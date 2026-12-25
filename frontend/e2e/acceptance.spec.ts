import { expect, test, type Browser, type Page } from "@playwright/test";
import { expectAccessible } from "./support/axe";
import { setUpUsers, signIn, signInAdministrator, type Account, type Accounts } from "./support/users";

// The Phase 6 success scenario (docs/specs/phase-6.json), on a fresh stack: the fixtures' month is
// 2026-11 and a second run on the same database finds that month already filled.
const PERIOD = "2026-11";
const FIXTURES = "../backend/tests/fixtures";
const FILES = ["ax.xlsx", "invoice_3dt.xlsx", "unit_listing.xlsx"];
// Hand-counted in backend/tests/fixtures/EXPECTED.md (Phase 6): devices of customer 542655552.
const CUSTOMER = "542655552";
const CUSTOMER_DEVICES = 42; // 44 less 2 inactive, not billed

let users: Accounts;

test.beforeAll(async ({ request }) => {
  users = await setUpUsers(request);
});

async function as(browser: Browser, who: Account): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await signIn(page, who);
  return page;
}

function menu(page: Page) {
  return page.getByRole("navigation", { name: "Main" });
}

/** Waits until the grid has loaded every page and returns the number of devices. */
async function devicesLoaded(page: Page): Promise<number> {
  await expect(page.getByText("Loading more…")).toHaveCount(0, { timeout: 60_000 });
  const text = await page.getByText(/^[\d,]+ devices? loaded$/).textContent();
  return Number(text!.replace(/[^\d]/g, ""));
}

test("Phase 6: imports, a run, dashboards, sharing and reset, with axe on every screen", async ({ browser }) => {
  test.setTimeout(600_000);
  let defaultWidgets = 0;

  await test.step("a Billing manager imports the fixtures, runs, publishes and sees the KPI row", async () => {
    const page = await as(browser, users.billing);
    await menu(page).getByRole("link", { name: "Imports" }).click();
    await page.getByLabel("Open a month").fill(PERIOD);
    await page.getByRole("button", { name: "Open", exact: true }).click();
    await expect(page.getByRole("combobox", { name: "Month" })).toHaveValue(PERIOD);
    await page.locator('input[type="file"]').setInputFiles(FILES.map((f) => `${FIXTURES}/${f}`));
    await expectAccessible(page, "Imports with files listed");
    await page.getByRole("button", { name: "Send 3 files" }).click();
    for (const file of FILES) {
      const review = page.getByRole("button", { name: `Review ${file}` });
      await expect(review).toBeVisible({ timeout: 60_000 });
      await review.click();
      await expectAccessible(page, `Imports, review of ${file}`);
      await page.getByRole("button", { name: "Confirm", exact: true }).click();
      await expect(review).toHaveCount(0, { timeout: 30_000 });
    }
    await page.getByRole("button", { name: "Start run" }).click();
    await expect(page.getByText(/Run #\d+ finished/)).toBeVisible({ timeout: 120_000 });
    await page.getByRole("button", { name: "Publish" }).click();
    await page.getByRole("group", { name: /^Publish run #\d+ for November 2026\?$/ }).getByRole("button", { name: "Publish" }).click();
    await expect(page.getByText(/Run #\d+ is published/)).toBeVisible();
    await expectAccessible(page, "Imports after publishing");

    await menu(page).getByRole("link", { name: "Dashboards" }).click();
    await expect(page.locator(".kpi-card").first()).toBeVisible();
    await expect(page.locator(".kpi-card")).toHaveCount(6);
    await expect(page.getByRole("heading", { name: "3DT invoiced devices" })).toBeVisible();
    defaultWidgets = await page.locator(".react-grid-item").count();
    await expectAccessible(page, "the default dashboard");

    // Only a real browser shows this: the question must come before the screen changes.
    await menu(page).getByRole("link", { name: "Rules & mappings" }).click();
    await page.getByRole("button", { name: "Add rule" }).click();
    await expect(page.getByText("Unsaved changes")).toBeVisible();
    await expectAccessible(page, "Rules with unsaved changes");
    const dismissed = page.waitForEvent("dialog").then((d) => d.dismiss());
    await menu(page).getByRole("link", { name: "Customers" }).click();
    await dismissed; // the question can open after the click returns
    await expect(page.getByText("Unsaved changes")).toBeVisible();
    const accepted = page.waitForEvent("dialog").then((d) => d.accept());
    await menu(page).getByRole("link", { name: "Customers" }).click();
    await accepted; // the question can open after the click returns
    await expect(page.getByRole("table", { name: "Customers" })).toBeVisible();
    await page.context().close();
  });

  const analyst = await as(browser, users.analyst);

  await test.step("an Analyst copies the default, adds a KPI card for one customer; it survives a reload and equals the grid", async () => {
    const page = analyst;
    await menu(page).getByRole("link", { name: "Dashboards" }).click();
    // Only a dashboard of one's own can be shared, so the card goes on a copy of the default.
    await page.getByRole("button", { name: "Copy" }).click();
    await page.getByLabel("Name of the copy").fill("Review");
    await page.getByRole("button", { name: "Make the copy" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Review" })).toBeVisible();
    await page.getByRole("button", { name: "Edit" }).click();
    await page.getByLabel("Widget to add").selectOption("kpi_card");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await page.getByRole("button", { name: "Settings of All devices" }).click();
    const form = page.getByRole("form", { name: "Settings of All devices" });
    await form.getByLabel("KPI").selectOption("devices");
    await form.getByRole("textbox", { name: "Customer" }).fill(CUSTOMER);
    await expectAccessible(page, "the dashboard in edit mode with widget settings");
    await form.getByRole("button", { name: "Apply" }).click();
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();

    await page.reload();
    const card = page.locator(".kpi-card", { hasText: CUSTOMER });
    await expect(card).toHaveCount(1);
    await expect(card.getByRole("link", { name: "All devices" })).toBeVisible();
    const shown = Number((await card.locator(".kpi-value").textContent())!.replace(/[^\d]/g, ""));
    expect(shown, "the card's number, worked out by hand").toBe(CUSTOMER_DEVICES);

    await card.getByRole("link", { name: "All devices" }).click();
    await expect(page.getByRole("table", { name: "Devices" })).toBeVisible();
    expect(await devicesLoaded(page), "the grid behind the card").toBe(shown);
    await page.goBack();
  });

  await test.step("the Analyst shares it with the Viewer role; the Viewer sees it read-only and copies it", async () => {
    await analyst.getByRole("button", { name: "Share" }).click();
    const dialog = analyst.getByRole("region", { name: /^Share / });
    await dialog.getByLabel("Share with").selectOption("role:viewer");
    await dialog.getByRole("button", { name: "Add" }).click();
    await expect(dialog.getByRole("list", { name: "Shared with" })).toContainText("Viewer");
    await expectAccessible(analyst, "the share dialog");
    await dialog.getByRole("button", { name: "Close" }).click();

    const viewer = await as(browser, users.viewer);
    const shared = menu(viewer).getByRole("list", { name: "Shared with me" }).getByRole("link").first();
    await shared.click();
    await expect(viewer.locator(".kpi-card", { hasText: CUSTOMER })).toHaveCount(1);
    await expect(viewer.getByRole("button", { name: "Edit" })).toHaveCount(0);
    await viewer.getByRole("button", { name: "Copy" }).click();
    await viewer.getByRole("button", { name: "Make the copy" }).click();
    await expect(viewer.getByRole("button", { name: "Edit" })).toBeVisible();
    await expect(viewer.locator(".kpi-card", { hasText: CUSTOMER })).toHaveCount(1);
    await expect(menu(viewer).getByRole("list", { name: "Own" }).getByRole("link")).toHaveCount(1);
    await viewer.context().close();
  });

  await test.step("the Analyst changes the default, then resets it and the default comes back", async () => {
    const page = analyst;
    await menu(page).getByRole("list", { name: "Default" }).getByRole("link").first().click();
    await expect(page.getByRole("heading", { level: 1, name: "Default" })).toBeVisible();
    await page.getByRole("button", { name: "Edit" }).click();
    await page.getByRole("button", { name: "Remove Matched" }).click();
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("button", { name: "Edit" })).toBeVisible();
    await expect(page.locator(".react-grid-item")).toHaveCount(defaultWidgets - 1);
    await page.getByRole("button", { name: "Reset to the default" }).click();
    await page.getByRole("group", { name: "Reset to the default?" }).getByRole("button", { name: "Reset" }).click();
    await expect(page.locator(".react-grid-item")).toHaveCount(defaultWidgets);
    await expect(page.getByRole("heading", { name: "Matched", exact: true })).toBeVisible();
  });

  await test.step("axe on Reconciliation, Customers, Devices, Trends, and dark mode", async () => {
    const page = analyst;
    await menu(page).getByRole("link", { name: "Reconciliation" }).click();
    for (const tab of ["Products", "Services", "Unexplained", "Active-units check", "Overdue billing", "Probable swaps"]) {
      await page.getByRole("link", { name: tab, exact: true }).click();
      await expect(page.getByText("Loading…")).toHaveCount(0);
      await expectAccessible(page, `Reconciliation, ${tab}`);
    }

    await menu(page).getByRole("link", { name: "Customers" }).click();
    await page.locator("tbody tr").first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectAccessible(page, "Customers with the drawer open");
    await page.keyboard.press("Escape");

    await menu(page).getByRole("link", { name: "Devices" }).click();
    await devicesLoaded(page);
    await expectAccessible(page, "Devices");
    await page.locator('[role="rowgroup"] [role="row"][data-row]').first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectAccessible(page, "Devices with the drawer open");
    await page.keyboard.press("Escape");

    await menu(page).getByRole("link", { name: "Trends" }).click();
    await expect(page.getByRole("heading", { name: "Trends" })).toBeVisible();
    await expectAccessible(page, "Trends");

    await page.locator("details.usermenu summary").click();
    await page.getByLabel("Theme").selectOption("dark");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expectAccessible(page, "Trends in dark mode");
    await menu(page).getByRole("link", { name: "Devices" }).click();
    await devicesLoaded(page);
    await expectAccessible(page, "Devices in dark mode");
    await menu(page).getByRole("link", { name: "Dashboards" }).click();
    await expect(page.locator(".kpi-card").first()).toBeVisible();
    await expectAccessible(page, "the dashboard in dark mode");
    await page.context().close();
  });

  await test.step("axe on Administration, as the Administrator", async () => {
    const page = await (await browser.newContext()).newPage();
    await signInAdministrator(page);
    await menu(page).getByRole("link", { name: "Administration" }).click();
    for (const tab of ["Users", "Roles", "Settings", "Audit log"]) {
      await page.getByRole("link", { name: tab, exact: true }).click();
      await expect(page.getByText(/^Loading/)).toHaveCount(0);
      await expectAccessible(page, `Administration, ${tab}`);
    }
    await page.context().close();
  });
});

// The team KPIs (ADR 0006, addendum of 23 December 2026) on the month Phase 6 published. Hand
// counts: backend/tests/fixtures/EXPECTED.md, Team KPIs. One month only, so the month-to-month
// cards show a dash; two months are in backend/tests/api/test_team_kpis_api.py.
const TEAMS: Record<string, Record<string, string>> = {
  Sales: { "Overdue AX lines": "0", "Customers with a gap": "19", "New unexplained": "—" },
  Support: { "Unexplained and silent": "2", "Unexplained for 2+ months": "—", "Open cases": String(22) },
  Implementation: { "Probable swaps": "14", "New unexplained": "—", "Active units not billed": "0" },
  Management: { "Match %": "66,88%", "New unexplained": "—", "Customers with a gap": "19", "Open cases": String(22) },
};
const DEVICE_CARDS = new Set(["Match %", "Unexplained and silent", "Probable swaps"]);
const UNMATCHED = 52;

test("Team KPIs: Operations opens each dashboard, each card opens its list, and downloads it", async ({ browser }) => {
  test.setTimeout(300_000);
  const page = await as(browser, users.operations);
  await page.setViewportSize({ width: 1440, height: 900 });
  const card = (name: string) => page.locator(".kpi-card", { has: page.getByRole("heading", { name, exact: true }) });

  for (const [team, cards] of Object.entries(TEAMS)) {
    await test.step(team, async () => {
      const open = async () => {
        await menu(page).getByRole("list", { name: "Ready-made" }).getByRole("link", { name: team }).click();
        await expect(page.getByRole("heading", { level: 1, name: team })).toBeVisible();
        await expect(page.locator(".kpi-card")).toHaveCount(Object.keys(cards).length);
      };
      await open();
      await expect(page.getByRole("button", { name: "Edit" })).toHaveCount(0);
      await expect(page.getByRole("button", { name: "Copy" })).toBeVisible();
      const cut = await page.locator(".react-grid-item").evaluateAll((all) =>
        all.filter((e) => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1).length);
      expect(cut, "cards that cut off their content at 1440 px").toBe(0);
      await expectAccessible(page, `the ${team} dashboard`);

      for (const [name, shown] of Object.entries(cards)) {
        await expect(card(name).locator(".kpi-value")).toHaveText(shown);
        const link = card(name).getByRole("link", { name, exact: true });
        if (shown === "—" || name === "Open cases") {
          await expect(link, `${name} has nothing Operations may open`).toHaveCount(0);
          continue;
        }
        await link.click();
        await expect(page).toHaveURL(/[?&]list=/);
        await expect(card(name)).toHaveCount(0); // the list's screen has replaced the dashboard
        await expect(page.getByText("Loading…")).toHaveCount(0);
        const rows = name === "Match %" ? UNMATCHED : Number(shown);
        if (DEVICE_CARDS.has(name)) expect(await devicesLoaded(page), name).toBe(rows);
        else if (rows === 0) await expect(page.getByText("No rows")).toBeVisible();
        else await expect(page.locator("main tbody tr"), name).toHaveCount(rows);
        await expect(page.getByRole("button", { name: "Download Excel" })).toBeEnabled();
        await expectAccessible(page, `the list behind ${name}`);
        await open();
      }
    });
  }

  await test.step("the Excel file of a list", async () => {
    await card("Match %").getByRole("link", { name: "Match %" }).click();
    await page.getByRole("button", { name: "Download Excel" }).click();
    const link = page.getByRole("link", { name: `Download unmatched_${PERIOD}.xlsx (${UNMATCHED} rows)` });
    await expect(link).toBeVisible({ timeout: 60_000 });
    const [file] = await Promise.all([page.waitForEvent("download"), link.click()]);
    expect(file.suggestedFilename()).toBe(`unmatched_${PERIOD}.xlsx`);
  });

  await test.step("a phone shows the dashboard without scrolling sideways", async () => {
    await menu(page).getByRole("list", { name: "Ready-made" }).getByRole("link", { name: "Management" }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.locator(".kpi-card")).toHaveCount(4);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  });
  await page.context().close();

  await test.step("a Viewer sees the numbers and the lists, but no download", async () => {
    const viewer = await as(browser, users.viewer);
    await menu(viewer).getByRole("list", { name: "Ready-made" }).getByRole("link", { name: "Implementation" }).click();
    await viewer.getByRole("link", { name: "Probable swaps", exact: true }).click();
    expect(await devicesLoaded(viewer)).toBe(14);
    await expect(viewer.getByRole("button", { name: "Download Excel" })).toHaveCount(0);
    await viewer.context().close();
  });
});

// The Phase 7 scenario (docs/specs/phase-7.json) on the month Phase 6 published. Two months are
// covered by backend/tests/api/test_cases_api.py: the fixtures hold one month only.
// Hand-counted in backend/tests/fixtures/EXPECTED.md (Phase 2): 22 unexplained devices, so
// publishing November opened 22 cases, none assigned yet.
const UNEXPLAINED = 22;

test("Phase 7: work a case, edit the rules with a preview, the mapping queue, with axe", async ({ browser }) => {
  test.setTimeout(300_000);

  await test.step("an Analyst opens a case, sees its month, adds a note and resolves it", async () => {
    const page = await as(browser, users.analyst);
    await menu(page).getByRole("link", { name: "Cases" }).click();
    await expect(page.getByRole("table").getByText(`Unassigned (${UNEXPLAINED})`, { exact: true })).toBeVisible();
    await expectAccessible(page, "Cases");
    await page.getByRole("table").getByRole("link").first().click();
    const drawer = page.getByRole("dialog");
    await expect(drawer.getByRole("region", { name: "Months" })).toContainText("November 2026: Unexplained");
    await drawer.getByLabel("New note").fill("Asked the reseller");
    await drawer.getByRole("button", { name: "Add note" }).click();
    // The saved note, in the list; the box still holds the text until the save comes back.
    await expect(drawer.getByRole("region", { name: "Notes" }).getByRole("listitem")).toContainText("Asked the reseller");
    await expect(drawer.getByLabel("New note")).toHaveValue("");
    await drawer.getByLabel("State").selectOption("resolved");
    await drawer.getByLabel("Reason").selectOption("billed_in_ax");
    await drawer.getByRole("button", { name: "Save" }).click();
    await expect(drawer.getByText("Resolved · Billed in AX")).toBeVisible();
    await expectAccessible(page, "Cases with the drawer open");
    await page.keyboard.press("Escape");
    await expect(page.getByRole("table").getByText(`Unassigned (${UNEXPLAINED - 1})`, { exact: true })).toBeVisible();
    await page.context().close();
  });

  await test.step("an Analyst gives every unexplained device a product, and undoes it", async () => {
    const page = await as(browser, users.analyst);
    page.on("dialog", (d) => void d.accept());
    await page.goto(`/#/devices?period=${PERIOD}&outcome=unexplained`);
    await page.getByRole("button", { name: `Select all (${UNEXPLAINED})` }).click();
    const bar = page.getByRole("group", { name: "Set by hand" });
    await bar.getByLabel("Product").selectOption("WITH U CAR");
    await expectAccessible(page, "Devices with devices ticked");
    await bar.getByRole("button", { name: `Apply to ${UNEXPLAINED} devices` }).click();
    await expect(page.getByText(`${UNEXPLAINED} devices changed.`)).toBeVisible();
    await expect(page.getByRole("cell", { name: "WITH U CAR", exact: true }).first()).toBeVisible();
    await page.getByRole("button", { name: "Undo" }).click();
    await expect(page.getByText("The change was undone.")).toBeVisible();
    await expect(page.getByRole("cell", { name: "WITH U CAR", exact: true })).toHaveCount(0);
    await page.context().close();
  });

  await test.step("a Billing manager adds a rule, previews it on the month and saves version 2", async () => {
    const page = await as(browser, users.billing);
    await menu(page).getByRole("link", { name: "Rules & mappings" }).click();
    await page.getByRole("button", { name: "Add rule" }).click();
    await page.getByLabel(/^Field of condition 1 of rule \d+$/).last().selectOption("customer");
    await page.getByLabel(/^Value of condition 1 of rule \d+$/).last().fill("No such customer");
    await page.getByLabel("Preview on").fill(PERIOD);
    await page.getByRole("button", { name: "Preview", exact: true }).click();
    await expect(page.getByText("No device would change outcome.")).toBeVisible({ timeout: 60_000 });
    await expectAccessible(page, "Rules with a preview");
    await page.getByLabel("What changed").fill("A rule that matches nothing yet");
    await page.getByRole("button", { name: "Save as new version" }).click();
    await expect(page.getByText("Saved as version 2. The next run uses it.")).toBeVisible();
    await page.getByRole("link", { name: "Mappings", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Companies without an AX customer" })).toBeVisible();
    await expect(page.getByText(/^Loading/)).toHaveCount(0);
    await expectAccessible(page, "Mappings");
    await page.context().close();
  });
});
