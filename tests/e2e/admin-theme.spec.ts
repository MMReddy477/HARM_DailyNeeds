import { expect, test, type Page } from "@playwright/test";
import { representativeDashboard } from "../fixtures/representative-dashboard";

async function textContrast(page: Page) {
  return page.evaluate(() => {
    type Color = number[];
    const context = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
    const parse = (value: string): Color => {
      // Canvas converts Tailwind's OKLCH colours and CSS colour mixes into sRGB.
      context.clearRect(0, 0, 1, 1); context.fillStyle = value; context.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = context.getImageData(0, 0, 1, 1).data;
      return [r, g, b, a / 255];
    };
    const blend = (top: Color, bottom: Color): Color => top.slice(0, 3).map((v, i) => v * (top[3] ?? 1) + bottom[i] * (1 - (top[3] ?? 1))).concat(1);
    const background = (element: Element | null): Color => element ? blend(parse(getComputedStyle(element).backgroundColor), background(element.parentElement)) : [255, 255, 255, 1];
    const luminance = (color: Color) => color.slice(0, 3).map((value) => { const v = value / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
    return Array.from(document.querySelectorAll("main h2, main h3, main .font-heading, main th, main [class*='text-[#'], main td[class*='text-purple-'], main input, main [data-slot='select-trigger'], main label, [data-slot='select-item'], [data-slot='dialog-content'] :is(h2, label, input)"))
      .filter((el) => el.getBoundingClientRect().height > 0 && getComputedStyle(el).visibility !== "hidden" && (el.textContent?.trim() || el.matches("input")))
      .slice(0, 100).map((el) => { const bg = background(el), foreground = blend(parse(getComputedStyle(el).color), bg); const a = luminance(foreground), b = luminance(bg); return { text: el.textContent?.slice(0, 50) || el.getAttribute("type"), contrast: (Math.max(a, b) + .05) / (Math.min(a, b) + .05), className: el.className }; });
  });
}

test("shared admin theme keeps headings, fields and amounts readable across tabs", async ({ page }, testInfo) => {
  test.setTimeout(180_000);
  // Every request is intercepted. This audit never submits or writes business data.
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const json = path.endsWith("/milk/tomorrow") ? { date: "2026-11-30", total_packets: 0, deliveries: [], pickups: [], skipped: [], order_plan: [], by_product: [] } : path.endsWith("/admin/recommendations") ? { items: [], limitations: [], generated_at: "2026-11-29T04:30:00Z", period_start: "2026-11-01", period_end: "2026-11-30" } : [];
    return route.fulfill({ json });
  });
  await representativeDashboard(page);
  await page.route("**/api/revenue**", (route) => route.fulfill({ json: [{ id: "theme-sale", type: "xerox-bw", recorded_date: "2026-11-29", created_at: "2026-11-29T04:00:00Z", amount: 12345.5, quantity: 25, description: "School project printing", product_name: "", commission: 0 }] }));
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const audits: unknown[] = [];
  const tabs = ["sales", "products", "categories", "inventory", "low-stock", "purchases", "expenses", "customers", "ledger", "closing", "pos", "dairy", "milk-subs", "school", "xerox", "rate-calculator", "money", "banners", "reviews", "reports", "alerts", "recommendations", "settings"];
  for (const theme of ["light", "dark"]) {
    await page.goto("/admin/sales");
    await expect(page.getByTestId("revenue-row-theme-sale")).toBeVisible();
    const dark = await page.locator(".admin-shell").evaluate((el) => el.classList.contains("admin-shell-dark"));
    if (dark !== (theme === "dark")) await page.getByTestId("admin-theme-toggle").click();
    for (const tab of tabs) {
      await page.goto(`/admin/${tab}`);
      await expect(page.getByTestId("admin-section-title")).toBeVisible();
      await page.clock.runFor(100);
      const audit = await textContrast(page);
      audits.push({ tab, theme, samples: audit.length });
      expect(audit.filter((item) => item.contrast < 4.5), `${tab} / ${theme}`).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${tab} page overflow`).toBe(true);
      if (tab === "inventory") await expect(page.getByTestId("admin-inventory-section")).not.toContainText("Invalid Date");
      if (["sales", "inventory", "expenses", "pos", "settings"].includes(tab)) await page.screenshot({ path: testInfo.outputPath(`${tab}-${theme}.png`), animations: "disabled" });
    }
    await page.goto("/admin/sales");
    await expect(page.getByTestId("revenue-row-theme-sale")).toContainText("₹12,345.5");
    await page.getByTestId("revenue-type-select").click();
    await expect(page.getByRole("listbox")).toBeVisible();
    expect((await textContrast(page)).filter((item) => item.contrast < 4.5)).toEqual([]);
    await page.keyboard.press("Escape");
    await page.goto("/admin/products");
    await page.getByRole("button", { name: "Add Product", exact: true }).click();
    await expect(page.getByTestId("product-form-dialog")).toBeVisible();
    expect((await textContrast(page)).filter((item) => item.contrast < 4.5)).toEqual([]);
    await page.screenshot({ path: testInfo.outputPath(`product-dialog-${theme}.png`), animations: "disabled" });
    await page.keyboard.press("Escape");
  }
  await page.goto("/admin/login");
  await expect(page.getByTestId("admin-login-form")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("login.png"), animations: "disabled" });
  expect(errors).toEqual([]);
  await testInfo.attach("all-tabs-theme-audit", { body: JSON.stringify(audits), contentType: "application/json" });
});

test("mobile dashboard shows transaction amount without sideways scrolling", async ({ page }) => {
  test.skip(page.viewportSize()!.width >= 768, "Mobile card layout only");
  await representativeDashboard(page);
  await page.goto("/admin");
  const recent = page.getByTestId("dashboard-recent-transactions");
  await expect(recent.locator("tbody tr")).toHaveCount(4);
  const rows = await recent.locator("tbody tr").evaluateAll((elements) => elements.map((row) => {
    const amount = row.querySelector("td:last-child")!.getBoundingClientRect();
    return { amountLeft: amount.left, amountRight: amount.right, viewport: window.innerWidth };
  }));
  for (const row of rows) { expect(row.amountLeft).toBeGreaterThanOrEqual(0); expect(row.amountRight).toBeLessThanOrEqual(row.viewport); }
});
