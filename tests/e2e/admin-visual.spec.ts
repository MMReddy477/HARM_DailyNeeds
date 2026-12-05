import { expect, test } from "@playwright/test";
import { representativeDashboard } from "../fixtures/representative-dashboard";

async function auditViewport(page: import("@playwright/test").Page) {
  return page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
    panels: Array.from(document.querySelectorAll(".command-panel,.step-one-card")).map((element) => {
      const box = element.getBoundingClientRect();
      return { name: element.getAttribute("data-testid") ?? element.className, left: box.left, right: box.right, height: box.height };
    }),
    amounts: Array.from(document.querySelectorAll(".step-one-card strong:not(.unavailable)")).map((element) => ({
      text: element.textContent, height: element.getBoundingClientRect().height, lineHeight: parseFloat(getComputedStyle(element).lineHeight),
    })),
  }));
}

async function auditContrast(page: import("@playwright/test").Page) {
  return page.evaluate(() => {
    type Color = number[];
    const parse = (value: string): Color => {
      const numbers = value.match(/[\d.]+/g)?.map(Number) ?? [0, 0, 0];
      return [numbers[0], numbers[1], numbers[2], numbers[3] ?? 1];
    };
    const blend = (top: Color, bottom: Color): Color => top.slice(0, 3).map((channel, index) => channel * top[3] + bottom[index] * (1 - top[3])).concat(1);
    const background = (element: Element | null): Color[] => {
      if (!element) return [[255, 255, 255, 1]];
      const style = getComputedStyle(element);
      const base = background(element.parentElement).map((color) => blend(parse(style.backgroundColor), color));
      const stops = style.backgroundImage.match(/rgba?\([^)]+\)/g);
      return stops ? stops.flatMap((stop) => base.map((color) => blend(parse(stop), color))).slice(0, 16) : base;
    };
    const luminance = (color: Color) => color.slice(0, 3).map((value) => {
      const normalized = value / 255;
      return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
    }).reduce((sum, value, index) => sum + value * [0.2126, 0.7152, 0.0722][index], 0);
    return [
      ".step-one-card-note", ".step-one-card-label", ".action-kpi:nth-child(1) strong",
      ".action-kpi:nth-child(2) strong", ".action-kpi:nth-child(3) strong",
      ".step-one-periods button[aria-pressed='true']", ".master-header-filters select",
      ".compact-target-body dt", ".compact-target-body dd", ".compact-target-ring strong",
    ].map((selector) => {
      const element = document.querySelector(selector)!;
      const foreground = parse(element instanceof SVGElement ? getComputedStyle(element).fill : getComputedStyle(element).color);
      const contrast = Math.min(...background(element).map((color) => {
        const front = luminance(blend(foreground, color));
        const back = luminance(color);
        return (Math.max(front, back) + 0.05) / (Math.min(front, back) + 0.05);
      }));
      return { selector, contrast };
    });
  });
}


test("visual audit across dashboard themes and controls", async ({ page }, testInfo) => {
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") browserErrors.push(message.text()); });
  await representativeDashboard(page);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/admin");
  await page.getByRole("button", { name: "Daily", exact: true }).click();
  await page.getByTestId("admin-theme-toggle").click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("12,500");
  await page.evaluate(() => document.fonts.ready);

  await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" });
  await page.clock.runFor(1800);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: testInfo.outputPath("dashboard-viewport.png"), animations: "disabled" });
  await page.screenshot({ path: testInfo.outputPath("dashboard-dark.png"), fullPage: true, animations: "disabled" });
  await page.locator("header").screenshot({ path: testInfo.outputPath("banner-dark.png"), animations: "disabled" });
  await page.getByTestId("dashboard-summary").screenshot({ path: testInfo.outputPath("summary-dark.png"), animations: "disabled" });
  await expect(page.getByTestId("dashboard-sales-target-progress")).toContainText("83.3%");
  await page.getByTestId("dashboard-sales-target-progress").evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - document.querySelector("header")!.getBoundingClientRect().height - 16));
  await page.getByTestId("dashboard-sales-target-progress").screenshot({ path: testInfo.outputPath("sales-target-dark.png"), animations: "disabled" });
  const darkContrast = await auditContrast(page);
  const initialLayout = await auditViewport(page);
  await page.getByRole("button", { name: "Monthly", exact: true }).click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  await page.screenshot({ path: testInfo.outputPath("monthly-summary.png"), animations: "disabled" });
  await page.getByRole("button", { name: "Daily", exact: true }).click();
  await page.getByTestId("admin-theme-toggle").click();
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: testInfo.outputPath("dashboard-light.png"), fullPage: true, animations: "disabled" });
  await page.locator("header").screenshot({ path: testInfo.outputPath("banner-light.png"), animations: "disabled" });
  await page.getByTestId("dashboard-summary").screenshot({ path: testInfo.outputPath("summary-light.png"), animations: "disabled" });
  await page.getByTestId("dashboard-sales-target-progress").evaluate((element) => window.scrollTo(0, element.getBoundingClientRect().top + window.scrollY - document.querySelector("header")!.getBoundingClientRect().height - 16));
  await page.getByTestId("dashboard-sales-target-progress").screenshot({ path: testInfo.outputPath("sales-target-light.png"), animations: "disabled" });
  const lightContrast = await auditContrast(page);
  const lightLayout = await auditViewport(page);
  if (await page.getByTestId("admin-mobile-menu-button").isVisible()) {
    await page.getByTestId("admin-mobile-menu-button").click();
    await page.screenshot({ path: testInfo.outputPath("navigation.png"), animations: "disabled" });
    const drawer = page.getByRole("dialog", { name: "Admin navigation" });
    await expect(drawer.getByRole("button", { name: "Close", exact: true })).toBeVisible();
    await drawer.getByRole("button", { name: "Close", exact: true }).click();
  }
  await testInfo.attach("layout-and-contrast", { body: JSON.stringify({ initialLayout, lightLayout, darkContrast, lightContrast }, null, 2), contentType: "application/json" });
  for (const layout of [initialLayout, lightLayout]) {
    expect(layout.scrollWidth, JSON.stringify(layout)).toBeLessThanOrEqual(layout.width);
    for (const panel of layout.panels) expect(panel.right, panel.name).toBeLessThanOrEqual(layout.width + 1);
    for (const amount of layout.amounts) expect(amount.height, amount.text ?? "metric").toBeLessThanOrEqual(amount.lineHeight * 1.1);
  }
  for (const result of [...darkContrast, ...lightContrast]) expect(result.contrast, result.selector).toBeGreaterThanOrEqual(4.5);
  expect(browserErrors).toEqual([]);
});

test("dashboard fits intermediate and narrow viewport widths", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "Breakpoint sweep uses one browser session.");
  await representativeDashboard(page);
  await page.goto("/admin");
  await page.getByRole("button", { name: "Monthly", exact: true }).click();
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" });
  const layouts = [];
  for (const width of [320, 360, 768, 1024, 1280, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.clock.runFor(300);
    const layout = await auditViewport(page);
    if ([360, 768, 1024].includes(width)) await page.screenshot({ path: testInfo.outputPath(`dashboard-${width}px.png`), fullPage: true, animations: "disabled" });
    layouts.push(layout);
    expect(layout.scrollWidth, `${width}px page overflow`).toBeLessThanOrEqual(width);
    for (const amount of layout.amounts) expect(amount.height, `${width}px: ${amount.text}`).toBeLessThanOrEqual(amount.lineHeight * 1.1);
    await page.getByTestId("dashboard-category-filter").selectOption("Stationery");
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${width}px category filter`).toBeLessThanOrEqual(width);
    await page.getByTestId("dashboard-category-filter").selectOption("");
  }
  await testInfo.attach("breakpoint-layouts", { body: JSON.stringify(layouts, null, 2), contentType: "application/json" });
});

test("reports have readable amounts and chart labels in both themes", async ({ page }, testInfo) => {
  await representativeDashboard(page);
  const browserErrors: string[] = [];
  page.on("pageerror", (error) => browserErrors.push(error.message));
  await page.goto("/admin/reports");
  await expect(page.getByTestId("report-period-30")).toContainText("4,86,250");
  await page.evaluate(() => document.fonts.ready);
  await page.clock.runFor(1000);
  await page.getByTestId("admin-theme-toggle").click();
  for (const theme of ["dark", "light"]) {
    await page.screenshot({ path: testInfo.outputPath(`reports-${theme}.png`), fullPage: true, animations: "disabled" });
    const layout = await auditViewport(page);
    expect(layout.scrollWidth).toBeLessThanOrEqual(layout.width);
    const colors = await page.locator(".recharts-cartesian-axis-tick-value").first().evaluate((element) => {
      const probe = document.createElement("span");
      probe.style.color = "var(--command-muted)";
      element.closest(".command-dashboard")!.append(probe);
      const expected = getComputedStyle(probe).color;
      probe.remove();
      return { fill: getComputedStyle(element).fill, expected };
    });
    expect(colors.fill).toBe(colors.expected);
    await page.getByText("Exports & closing reports", { exact: true }).click();
    await expect(page.getByTestId("export-excel-button")).toBeVisible();
    await page.getByText("Exports & closing reports", { exact: true }).click();
    await page.getByTestId("admin-theme-toggle").click();
  }
  expect(browserErrors).toEqual([]);
});
