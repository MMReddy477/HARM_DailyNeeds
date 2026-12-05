import { expect, test } from "@playwright/test";
import { mockAdminDashboard, reportFixture } from "../fixtures/admin-dashboard";


test("compact summary shows four financial cards without a decorative photo", async ({ page }) => {
  const requests = await mockAdminDashboard(page);
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("dashboard-storefront")).toHaveCount(0);
  await expect(page.getByTestId("admin-section-title")).toHaveText("Business Dashboard");
  await expect(page.locator(".step-one-card")).toHaveCount(4);
  await expect(page.getByTestId("kpi-total-sales")).toContainText("₹100");
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹40");
  await expect(page.getByTestId("pnl-gross-profit")).toContainText("₹40");
  await expect(page.getByTestId("pnl-operating-expenses")).toContainText("₹0");
  await expect(page.getByTestId("dashboard-period-today")).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => requests.some((url) => url.includes("exclude_demo=true"))).toBe(true);
  await expect(page.getByTestId("dashboard-quick-actions")).toBeVisible();
});

test("daily weekly monthly tabs update all summary amounts", async ({ page }) => {
  const requests = await mockAdminDashboard(page);
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await page.getByRole("button", { name: "Weekly", exact: true }).click();
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹80");
  await expect(page.getByTestId("dashboard-period-this_week")).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Monthly", exact: true }).click();
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹90");
  await expect.poll(() => requests.some((url) => url.includes("period=this_month"))).toBe(true);
  await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹40");
});

test("category selection updates the selected period report", async ({ page }) => {
  const requests = await mockAdminDashboard(page);
  await page.route("**/api/admin/dashboard-report**", (route) => {
    const url = route.request().url(); requests.push(url);
    return route.fulfill({ json: new URL(url).searchParams.get("category") === "Stationery" ? { ...reportFixture, revenue_ex_tax: 20, gross_profit: 8, net_operating_profit: 8 } : reportFixture });
  });
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await page.getByTestId("dashboard-category-filter").selectOption("Stationery");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("₹20");
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("₹8");
  await expect.poll(() => requests.some((url) => url.includes("category=Stationery"))).toBe(true);
});

test("missing costs show unavailable profit with a review action", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.route("**/api/admin/dashboard-report**", (route) => route.fulfill({ json: { ...reportFixture, costs_complete: false, gross_profit: null, net_operating_profit: null } }));
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("Unavailable");
  await expect(page.getByTestId("pnl-gross-profit")).toContainText("Unavailable");
  await page.getByLabel("Dashboard data notes").click();
  await page.getByTestId("dashboard-financial-warning").getByRole("button", { name: "Review costs" }).click();
  await expect(page.getByTestId("admin-reports-section")).toBeVisible();
});

test("failed data has a retry action and no fake zero values", async ({ page }) => {
  await mockAdminDashboard(page);
  let fail = true;
  await page.route("**/api/admin/dashboard-report**", (route) => fail ? route.fulfill({ status: 503, json: { detail: "Unavailable" } }) : route.fulfill({ json: reportFixture }));
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("Unavailable");
  await page.getByLabel("Dashboard data notes").click();
  await expect(page.getByTestId("dashboard-financial-warning")).toBeVisible();
  fail = false;
  await page.getByTestId("dashboard-financial-warning").getByRole("button", { name: "Retry" }).click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("₹100");
});

test("empty records show actual zero totals and losses use a separate colour", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.route("**/api/admin/dashboard-report**", (route) => route.fulfill({ json: { ...reportFixture, revenue_ex_tax: 0, gross_profit: 0, operating_expenses: 50, net_operating_profit: -50 } }));
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("₹0");
  await expect(page.getByTestId("kpi-net-operating-profit").locator("strong")).toHaveClass("negative");
  await expect(page.getByTestId("kpi-net-operating-profit")).toContainText("50");
});

test("data scope lives in settings and stays labeled on the dashboard", async ({ page }) => {
  const requests = await mockAdminDashboard(page);
  await page.goto("/admin/settings");
  await expect(page.getByTestId("dashboard-data-scope")).toHaveValue("business");
  await page.getByTestId("dashboard-data-scope").selectOption("demo");
  await page.goto("/admin");
  await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect.poll(() => requests.some((url) => url.includes("demo_only=true"))).toBe(true);
  await page.getByLabel("Dashboard data notes").click();
  await expect(page.getByTestId("dashboard-demo-note")).toBeVisible();
  await expect(page.getByTestId("dashboard-data-health")).toHaveCount(0);
  await page.goto("/admin/settings");
  await expect(page.getByTestId("dashboard-data-scope")).toHaveValue("demo");
});

test("theme selection and global ledger search keep working", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.locator(".admin-shell")).not.toHaveClass(/admin-shell-dark/);
  await page.getByTestId("admin-theme-toggle").click();
  await page.reload();
  await expect(page.locator(".admin-shell")).toHaveClass(/admin-shell-dark/);
  await page.getByRole("button", { name: "Open search", exact: true }).click();
  await page.getByTestId("admin-global-search").fill("H-204");
  await page.getByTestId("admin-global-search").press("Enter");
  await expect(page.getByRole("textbox", { name: "Search", exact: true })).toHaveValue("H-204");
});

test("quick actions still reach the existing billing and finance pages", async ({ page }) => {
  await mockAdminDashboard(page);
  for (const [action, title] of [["New Bill", "Billing & POS"], ["Add Purchase", "Purchases"], ["Add Expense", "Expenses"], ["Daily Closing", "Daily Closing"]]) {
    await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click(); 
    await page.getByTestId("dashboard-quick-actions").getByRole("button", { name: action, exact: true }).click();
    await expect(page.getByTestId("admin-section-title")).toHaveText(title);
  }
});

test("purchase planning keeps quantity validation and unsaved drafts", async ({ page }, testInfo) => {
  await mockAdminDashboard(page);
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() === "POST" && new URL(request.url()).pathname === "/api/purchases") writes.push(request.url()); });
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click(); 
  await page.getByTestId("dashboard-quick-actions").getByRole("button", { name: "Add Purchase", exact: true }).click();
  await page.getByText("Purchase planning", { exact: true }).click();
  const planner = page.getByTestId("dashboard-purchase-planner");
  await planner.getByRole("spinbutton", { name: "Order quantity for Pencil", exact: true }).fill("3");
  await expect(page.getByTestId("purchase-plan-total")).toHaveText("₹530");
  await planner.getByRole("spinbutton", { name: "Purchase budget limit", exact: true }).fill("500");
  await expect(page.getByTestId("purchase-budget-status")).toHaveText("₹30 over budget");
  const table = planner.getByRole("region", { name: "Purchase suggestions table" });
  await table.evaluate((element) => { element.scrollLeft = element.scrollWidth; });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  await testInfo.attach("planner-layout", { body: JSON.stringify(await page.evaluate(() => {
    const element = document.querySelector("[data-testid='purchase-plan-low-pencil'] button")!;
    const box = element.getBoundingClientRect();
    return { scrollX, scrollY, width: innerWidth, scrollWidth: document.documentElement.scrollWidth, visual: visualViewport ? { scale: visualViewport.scale, left: visualViewport.offsetLeft, top: visualViewport.offsetTop, width: visualViewport.width, height: visualViewport.height } : null, button: { x: box.x, y: box.y, width: box.width, height: box.height } };
  })), contentType: "application/json" });
  await page.getByTestId("purchase-plan-low-pencil").getByRole("button", { name: "Review", exact: true }).click();
  await expect(page.getByTestId("purchase-draft-note")).toBeVisible();
  await expect(page.getByTestId("purchase-qty-input")).toHaveValue("3");
  expect(writes).toHaveLength(0);
});

test("target progress follows tabs without applying store-wide targets to categories", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  const target = page.getByTestId("dashboard-sales-target-progress");
  await expect(target).toContainText("10.0%");
  await expect(page.getByRole("progressbar", { name: "Daily sales target" })).toHaveAttribute("aria-valuenow", "10");
  await page.getByTestId("dashboard-category-filter").selectOption("Stationery");
  await expect(target).toContainText("Not set");
  await page.getByTestId("dashboard-category-filter").selectOption("");
  await page.getByRole("button", { name: "Monthly", exact: true }).click();
  await expect(target).toContainText("5.0%");
  await page.getByRole("button", { name: "Weekly", exact: true }).click();
  await expect(target).toContainText("Not set");
  await expect(target.getByRole("progressbar")).toHaveCount(0);
});

test("target overachievement preserves percent and labels surplus accurately", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.route("**/api/settings", (route) => route.fulfill({ json: { rates: {}, daily_sales_target: 50, monthly_sales_target: 25 } }));
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  const target = page.getByTestId("dashboard-sales-target-progress");
  await expect(target).toContainText("200.0%");
  await expect(target).toContainText("Above target");
  await expect(target.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
});

test("command banner exposes search destinations and a working account menu", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.goto("/admin"); await page.getByRole("button", { name: "Daily", exact: true }).click();
  await expect(page.getByTestId("admin-section-title")).toHaveText("Business Dashboard");
  await page.keyboard.press("Control+k");
  await expect(page.getByTestId("admin-global-search")).toBeFocused();
  await page.getByTestId("admin-global-search").fill("Pencil");
  await page.getByRole("button", { name: "Search Products", exact: true }).click();
  await expect(page.getByTestId("products-search-input")).toHaveValue("Pencil");
  await page.getByTestId("admin-email").click();
  await page.getByRole("button", { name: "Account settings", exact: true }).click();
  await expect(page.getByTestId("admin-section-title")).toHaveText("Settings");
});
