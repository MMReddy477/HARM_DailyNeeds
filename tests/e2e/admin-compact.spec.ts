import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { representativeDashboard } from "../fixtures/representative-dashboard";
import { mockAdminDashboard } from "../fixtures/admin-dashboard";

const output = path.resolve(__dirname, "../../docs/qa/admin-dashboard/compact-2026-12-05");

test("compact dashboard fits required desktop viewports without clipping", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "Desktop viewport sweep");
  await representativeDashboard(page);
  await page.goto("/admin/dashboard");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  await page.evaluate(() => document.fonts.ready);
  fs.mkdirSync(output, { recursive: true });
  const results = [];
  for (const [width, height] of [[1366, 768], [1440, 900], [1536, 864], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    await page.screenshot({ path: path.join(output, `desktop-${width}x${height}.png`), animations: "disabled", fullPage: true });
    const audit = await page.evaluate(() => {
      const outside = [];
      for (const panel of document.querySelectorAll(".compact-dashboard .master-panel")) {
        const box = panel.getBoundingClientRect();
        for (const item of panel.querySelectorAll("h2, dt, dd, th, td, strong")) {
          const child = item.getBoundingClientRect();
          if (child.bottom > box.bottom + 1 || child.right > box.right + 1 || child.left < box.left - 1) outside.push({ panel: panel.getAttribute("data-testid"), text: item.textContent, child: child.toJSON(), box: box.toJSON() });
        }
      }
      return { width: innerWidth, height: innerHeight, scrollWidth: document.documentElement.scrollWidth, scrollHeight: document.documentElement.scrollHeight, outside };
    });
    results.push(audit);
  }
  fs.writeFileSync(path.join(output, "viewport-audit.json"), JSON.stringify(results, null, 2));
  for (const item of results) {
    expect(item.outside, `${item.width}x${item.height}`).toEqual([]);
    expect(item.scrollWidth).toBeLessThanOrEqual(item.width);
    expect(item.scrollHeight).toBeLessThanOrEqual(item.height);
  }
});

test("compact panels, alerts, source states and responsive screenshots", async ({ page }, testInfo) => {
  await representativeDashboard(page);
  await page.goto("/admin/dashboard");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  await expect(page.locator(".action-kpi")).toHaveCount(4);
  await expect(page.locator(".compact-kpi-icon")).toHaveCount(4);
  if (testInfo.project.name === "desktop") {
    const selectedStyle = await page.getByTestId("sidebar-dashboard").evaluate((element) => getComputedStyle(element).backgroundImage);
    expect(selectedStyle).toContain("linear-gradient");
  }
  await expect(page.getByTestId("dashboard-storefront")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-recent-transactions").locator("tbody tr")).toHaveCount(4);
  await expect(page.locator(".compact-alert-grid button")).toHaveCount(2);
  await expect(page.locator(".compact-dashboard .recharts-wrapper")).toHaveCount(0);
  await expect(page.getByTestId("dashboard-cash-closing")).toContainText("Not counted");
  await expect(page.getByTestId("dashboard-cash-closing")).toContainText("UPI collected today");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  fs.mkdirSync(output, { recursive: true });
  await page.screenshot({ path: path.join(output, `${testInfo.project.name}.png`), animations: "disabled", fullPage: true });
});

test("signed out dashboard redirects to login", async ({ page }) => {
  await mockAdminDashboard(page);
  await page.route("**/api/auth/me", (route) => route.fulfill({ status: 401, json: { detail: "Authentication required" } }));
  await page.goto("/admin/dashboard");
  await expect(page).toHaveURL(/\/admin\/login/);
  await expect(page.getByTestId("dashboard-root")).toHaveCount(0);
});
