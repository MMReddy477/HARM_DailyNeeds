import { expect, test } from "@playwright/test";
import { mockAdminDashboard, reportFixture } from "../fixtures/admin-dashboard";

test("expense save refreshes dashboard and reports without a page reload", async ({ page }) => {
  await mockAdminDashboard(page);
  let amount = 0;
  const expense = () => ({ id: "e1", amount, amount_paise: Math.round(amount * 100), category: "Utilities", business_category: "Stationery", payment_method: "cash", occurred_on: "2026-12-03", entry_type: "expense", status: "posted", created_by: "owner", created_at: "2026-12-03T04:00:00Z", vendor: "", reference: "", note: "" });
  await page.route("**/api/admin/expenses", (route) => {
    if (route.request().method() === "POST") { amount = route.request().postDataJSON().amount; return route.fulfill({ json: expense(), status: 201 }); }
    return route.fulfill({ json: amount ? [expense()] : [] });
  });
  await page.route("**/api/admin/dashboard-report**", (route) => route.fulfill({ json: { ...reportFixture, revenue_ex_tax: 100, gross_profit: 40, cogs: 60, operating_expenses: amount, net_operating_profit: 40 - amount } }));
  await page.goto("/admin");
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹40");
  await expect(page.getByRole("group", { name: "Summary period" })).toBeVisible();
  const periodInHeader = await page.getByRole("group", { name: "Summary period" }).evaluate((el) => Boolean(el.closest(".compact-dashboard-toolbar")));
  expect(periodInHeader).toBe(true);
  await page.getByTestId("dashboard-quick-actions").getByRole("button", { name: "Add Expense", exact: true }).click();
  await page.getByLabel("Amount (INR)").fill("5.25");
  await page.getByLabel("Expense category", { exact: true }).fill("Utilities");
  await page.getByRole("button", { name: "Record expense", exact: true }).click();
  await expect(page.getByText("Utilities", { exact: true }).first()).toBeVisible();
  // Navigate inside React so the test exercises cache invalidation, not a reload.
  if (page.viewportSize()!.width < 1024) await page.getByTestId("admin-mobile-menu-button").click();
  await page.locator(page.viewportSize()!.width < 1024 ? ".admin-mobile-sidebar" : ".admin-sidebar").getByTestId("sidebar-dashboard").click();
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹34.75");
  await expect(page.getByTestId("pnl-operating-expenses")).toContainText("₹5.25");
  await page.getByTestId("dashboard-quick-actions").getByRole("button", { name: "View Reports", exact: true }).click();
  await expect(page.getByTestId("report-period-30")).toContainText("₹34.75");
});

test("open bill reprices after catalog and settings refresh and matches its receipt", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.clock.install({ time: new Date("2026-12-03T04:00:00Z") });
  let price = 20, cost = 10, tax = 0, rate = 2.5;
  await page.route("**/api/products?*", (route) => route.fulfill({ json: [{ id: "p1", name: "Test Pen", price, cost_price: cost, stock: 10, available: true, category: "Stationery", brand: "", image: "", reorder_level: 1 }] }));
  await page.route("**/api/settings", (route) => route.fulfill({ json: { rates: { "xerox-bw": rate }, tax_percent: tax } }));
  await page.route("**/api/bills", (route) => {
    const payload = route.request().postDataJSON();
    expect(payload.items.map((line: { price: number }) => line.price)).toEqual([35, 3]);
    return route.fulfill({ status: 201, json: { ...payload, id: "test-bill", number: "TEST-1", recorded_date: "2026-12-03", created_at: "2026-12-03T04:00:00Z", subtotal: 44, tax: 2.2, total: 46.2, profit: 32, points_earned: 0, points_balance: 0 } });
  });
  await page.goto("/admin/pos");
  await page.getByTestId("pos-search-input").fill("Test Pen");
  await page.getByTestId("pos-add-p1").click();
  await page.getByTestId("pos-service-qty").fill("3");
  await page.getByTestId("pos-service-add").click();
  await expect(page.getByTestId("pos-total")).toHaveText("₹27.5");
  price = 35; cost = 12; tax = 5; rate = 3;
  await page.clock.runFor(31_000);
  await expect(page.getByTestId("pos-total")).toHaveText("₹46.2");
  await page.getByTestId("pos-checkout-button").click();
  await expect(page.getByTestId("pos-receipt-dialog")).toContainText("TOTAL: Rs.46.2");
  await expect(page.getByTestId("pos-receipt-dialog")).toContainText("Unavailable — sale costs are missing");
});
