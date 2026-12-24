import { expect, test, type Page } from "@playwright/test";
import { expectAccessible } from "./support/axe";
import { setUpUsers, signIn, type Accounts } from "./support/users";

// Matching columns by hand and removing (ADR 0009 and 0010), in a month of its own so that it does
// not touch the acceptance test's November. Every value is made up.
const PERIOD = "2026-10";
const listing = (title: string, units: string[]) => ({
  mimeType: "text/csv",
  buffer: Buffer.from([
    `Unit Listing Report as at ${title};;;;;`, "Time Zone: (GMT+03:00) Athens;;;;;", ";;;;;",
    "Device;Client;Unit Name;Unit condition;Product Info;Last data received",
    ...units.map((u, i) => `${u};Example ${i};ABC-${1000 + i};Active;Tracker;30/09/2026 10:00`),
  ].join("\n")),
});

let users: Accounts;

test.beforeAll(async ({ request }) => {
  users = await setUpUsers(request);
});

async function send(page: Page, name: string, title: string, units: string[]) {
  await page.locator('input[type="file"]').setInputFiles({ name, ...listing(title, units) });
  await page.getByRole("button", { name: "Send 1 file" }).click();
}

const files = (page: Page) => page.getByRole("table", { name: "The month's files" });

test("a file with other headings is matched once, the next loads by itself, then both are removed", async ({ page }) => {
  await signIn(page, users.billing);
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Imports" }).click();

  await test.step("open the month", async () => {
    await page.getByLabel("Open a month").fill(PERIOD);
    await page.getByRole("button", { name: "Open", exact: true }).click();
    await expect(page.getByRole("combobox", { name: "Month" })).toHaveValue(PERIOD);
  });

  await test.step("match the columns of the first file", async () => {
    await send(page, "units_a.csv", "01 Oct 2026 01:17", ["A1", "B2", "C3"]);
    await expect(files(page).getByRole("row", { name: /units_a\.csv.*Needs columns/ })).toBeVisible({ timeout: 60_000 });
    await files(page).getByRole("button", { name: "Match columns of units_a.csv" }).click();
    const form = page.getByRole("form", { name: "Match columns: units_a.csv" });
    await expect(form.getByLabel(/^Device ID/)).toHaveValue("Device");
    await expect(form.getByText("e.g. A1, B2, C3")).toBeVisible();
    await expect(form.getByRole("button", { name: "Load file" })).toBeDisabled();
    await expectAccessible(page, "Match columns");
    await form.getByLabel(/^Unit status/).selectOption("Unit condition");
    await form.getByRole("button", { name: "Load file" }).click();
    await expect(page.getByText(/^Columns matched by E2E Billing manager on /)).toBeVisible({ timeout: 60_000 });
    await expect(page.getByRole("list", { name: "Counts of units_a.csv" })).toContainText("Unique devices3");
    await expectAccessible(page, "the review of a matched file");
    await page.getByRole("button", { name: "Confirm", exact: true }).click();
    await expect(files(page).getByRole("row", { name: /units_a\.csv.*Confirmed/ })).toBeVisible();
  });

  await test.step("the next file with those headings loads by itself", async () => {
    await send(page, "units_b.csv", "02/10/2026 01:17", ["A1", "B2"]);
    await files(page).getByRole("button", { name: "Review units_b.csv" }).click({ timeout: 60_000 });
    await expect(page.getByText(/^Read with the columns E2E Billing manager matched on /)).toBeVisible();
  });

  await test.step("remove one file", async () => {
    await files(page).getByRole("button", { name: "Remove units_b.csv" }).click();
    const ask = page.getByRole("group", { name: "Remove units_b.csv?" });
    await expect(ask.getByText("This can't be undone.")).toBeVisible();
    await expectAccessible(page, "the question before removing a file");
    await ask.getByRole("button", { name: "Remove" }).click();
    await expect(page.getByText("units_b.csv was removed.")).toBeVisible();
    await expect(files(page).getByRole("row", { name: /units_b\.csv/ })).toHaveCount(0);
  });

  await test.step("delete the month, after typing it", async () => {
    await page.getByRole("button", { name: "Delete month" }).click();
    const ask = page.getByRole("group", { name: "Delete October 2026?" });
    await expect(ask.getByRole("button", { name: "Delete" })).toBeDisabled();
    await expectAccessible(page, "the question before deleting a month");
    await ask.getByLabel(`Type ${PERIOD} to delete it`).fill(PERIOD);
    await ask.getByRole("button", { name: "Delete" }).click();
    await expect(page.getByText("October 2026 was deleted.")).toBeVisible();
    await expect(page.getByRole("option", { name: /October 2026/ })).toHaveCount(0);
  });
});
