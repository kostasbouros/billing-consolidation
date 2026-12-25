import { expect, test } from "@playwright/test";

// The spec's scroll target: with 18,000 devices loaded, jumping to the last one shows it within a
// second, and the grid draws only the rows on screen. The API is a stand-in, so no stack is needed
// beyond the web app itself.
const TOTAL = 18_000;
const PAGE = 200;
const key = (i: number) => `SYN${String(i).padStart(5, "0")}`;

const ME = {
  id: 3, email: "analyst@example.test", display_name: "Analyst", csrf_token: "csrf", mfa: "ok",
  permissions: ["dashboards:read", "runs:read"],
};
const RUN = {
  id: 1, period: "2026-11", status: "published", published_at: "2026-12-01T09:00:00Z", ax_batch_ids: [], td_batch_ids: [],
  unit_batch_id: null, created_at: "2026-12-01T08:00:00Z", started_at: null, finished_at: null, started_by: null,
  published_by: null, engine_version: "1", rule_set_id: null, integrity_ok: true, integrity_failures: null, totals: null,
};

function device(i: number) {
  return {
    device_key: key(i), outcome: "matched_id", on_invoice: true, on_ax: true, customer_key: `C${i % 97}`, customer_from_ax: true,
    td_services: [], ax_entities: [], ax_products: [], probable_swap: false,
    td_region: "greece", td_company: null, td_unit_name: null, td_invoice_no: null,
    ax_billing_customer_code: null, ax_billing_customer_name: null, ax_vehicle: null,
    review_reason: null, unexplained_group: null, unit_status: "Active", last_data_days: null,
    product_info: null, unit_model: null, sim: null, created_date: null,
  };
}

/** Page n (1-based) of the devices, with the next page's cursor. */
function devicesPage(n: number) {
  const first = (n - 1) * PAGE + 1;
  const items = Array.from({ length: Math.min(PAGE, TOTAL - first + 1) }, (_, i) => device(first + i));
  return { items, next_cursor: first + PAGE <= TOTAL ? `p${n}` : null };
}

test("18,000 devices: the last one shows within a second of End, and few rows are drawn", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("portal.lang", "en"));
  // Only the API: a glob such as **/api/** would also catch the dev server's /src/api/ modules.
  await page.route((url) => url.pathname.startsWith("/api/"), async (route) => {
    const url = new URL(route.request().url());
    const json = (body: unknown) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
    if (url.pathname === "/api/v1/auth/me") return json(ME);
    if (url.pathname === "/api/v1/runs") return json({ items: [RUN], next_cursor: null });
    if (url.pathname === "/api/v1/dashboards") return json([]);
    if (url.pathname === "/api/v1/runs/1/devices") {
      // Cursor pN asks for page N + 1; no cursor is page 1.
      const cursor = url.searchParams.get("cursor");
      return json(devicesPage(cursor ? Number(cursor.slice(1)) + 1 : 1));
    }
    return route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ title: "Not found" }) });
  });

  const started = Date.now();
  await page.goto("/#/devices?period=2026-11&run=1");
  await expect(page.getByText("18,000 devices loaded")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("Loading more…")).toHaveCount(0);
  console.log(`18,000 devices loaded in ${Date.now() - started} ms (90 pages of 200 from a stand-in API)`);
  expect(await page.locator("[role=row]").count(), "rows drawn at the top").toBeLessThan(100);

  await page.locator("[role=row][data-row]").first().click();
  await page.keyboard.press("Escape"); // the click opens the drawer; End is the grid's
  await page.locator("[role=row][data-row]").first().focus();
  const pressed = Date.now();
  await page.keyboard.press("End");
  await expect(page.getByText(key(TOTAL), { exact: true })).toBeVisible({ timeout: 1_000 });
  console.log(`the last device showed ${Date.now() - pressed} ms after End`);
  await expect(page.locator("[role=row][aria-selected=true]")).toContainText(key(TOTAL));
  expect(await page.locator("[role=row]").count(), "rows drawn at the end").toBeLessThan(100);

  await page.keyboard.press("Home");
  await expect(page.getByText(key(1), { exact: true })).toBeVisible({ timeout: 1_000 });

  // Sorted by device, then reversed: the last device comes to the top.
  const first = page.locator("[role=row][data-row='0']");
  const header = page.getByRole("columnheader", { name: "Device", exact: true }).getByRole("button");
  await header.click();
  await expect(first).toContainText(key(1));
  const clicked = Date.now();
  await header.click();
  await expect(first).toContainText(key(TOTAL), { timeout: 1_000 });
  console.log(`18,000 devices sorted in ${Date.now() - clicked} ms`);
});
