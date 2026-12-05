import { expect, test } from "@playwright/test";
import { representativeDashboard } from "../fixtures/representative-dashboard";
import { reportFixture } from "../fixtures/admin-dashboard";

async function layout(page: import("@playwright/test").Page) {
  return page.evaluate(() => {
    const overlaps: unknown[] = [];
    for (const row of document.querySelectorAll(".master-panel dl > div")) {
      const name = row.querySelector("dt")!.getBoundingClientRect(), value = row.querySelector("dd")!.getBoundingClientRect();
      if (name.right > value.left + 1 && name.top < value.bottom && value.top < name.bottom) overlaps.push({ text: row.textContent, labelRight: name.right, valueLeft: value.left });
    }
    const headerParts = Array.from(document.querySelectorAll(".admin-header-title,.dashboard-header-filters-slot,.admin-header-actions")).map((element) => ({ name: element.className, box: element.getBoundingClientRect() })).filter((part) => part.box.width > 0 && part.box.height > 0);
    for (let i = 0; i < headerParts.length; i++) for (let j = i + 1; j < headerParts.length; j++) {
      const a = headerParts[i].box, b = headerParts[j].box;
      if (a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1) overlaps.push({ field: "Header controls", first: headerParts[i].name, second: headerParts[j].name });
    }
    const stockRing = document.querySelector(".stock-health-ring")?.getBoundingClientRect();
    const inventoryTotal = document.querySelector(".master-stock-health .master-total-received")?.getBoundingClientRect();
    if (stockRing && inventoryTotal && stockRing.left < inventoryTotal.right && stockRing.right > inventoryTotal.left && stockRing.top < inventoryTotal.bottom && stockRing.bottom > inventoryTotal.top) overlaps.push({ field: "Inventory ring and value" });
    const tabs = document.querySelector(".step-one-periods")!.getBoundingClientRect();
    const tabOverflow = Array.from(document.querySelectorAll(".step-one-periods button")).filter((element) => element.getBoundingClientRect().right > tabs.right + 1).map((element) => element.textContent);
    const clippedTables = Array.from(document.querySelectorAll(".master-table-wrap")).filter((element) => element.scrollHeight > element.clientHeight + 1).map((element) => ({ name: element.closest("section")?.getAttribute("data-testid"), height: element.clientHeight, scrollHeight: element.scrollHeight }));
    return { tabOverflow, clippedTables, width: document.documentElement.clientWidth, scrollWidth: document.documentElement.scrollWidth, height: document.documentElement.clientHeight, scrollHeight: document.documentElement.scrollHeight, overlaps, cards: Array.from(document.querySelectorAll(".step-one-card")).map((element) => { const card = element.getBoundingClientRect(), amount = element.querySelector("strong")!.getBoundingClientRect(); return { text: element.textContent, cardRight: card.right, amountRight: amount.right }; }), panels: Array.from(document.querySelectorAll(".master-panel,.master-target-panel")).map((element) => { const box = element.getBoundingClientRect(); return { name: element.getAttribute("data-testid"), top: box.top, bottom: box.bottom, height: box.height, scrollHeight: element.scrollHeight }; }), actionsBottom: document.querySelector(".action-dashboard-actions")!.getBoundingClientRect().bottom };
  });
}

test("final master dashboard fits and keeps values clear", async ({ page }, testInfo) => {
  await representativeDashboard(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/admin");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  await page.evaluate(() => document.fonts.ready);

  await page.clock.runFor(800);
  const initial = await layout(page);
  await testInfo.attach("master-layout", { body: JSON.stringify(initial, null, 2), contentType: "application/json" });
  expect(initial.scrollWidth).toBeLessThanOrEqual(initial.width);
  expect(initial.overlaps).toEqual([]);
  expect(initial.tabOverflow).toEqual([]);
  for (const card of initial.cards) expect(card.amountRight, card.text ?? "amount").toBeLessThanOrEqual(card.cardRight);
  if (testInfo.project.name === "desktop") {
    expect(initial.scrollHeight).toBeLessThanOrEqual(initial.height);
    expect(initial.clippedTables).toEqual([]);
    expect(initial.actionsBottom).toBeLessThanOrEqual(initial.height);
  }
  await page.screenshot({ path: testInfo.outputPath("master-light.png"), fullPage: testInfo.project.name !== "desktop", animations: "disabled" });
  await page.locator("header").screenshot({ path: testInfo.outputPath("banner-light.png") });
  await page.getByTestId("admin-theme-toggle").click();
  await page.screenshot({ path: testInfo.outputPath("master-dark.png"), fullPage: testInfo.project.name !== "desktop", animations: "disabled" });
  expect(errors).toEqual([]);
});

test("English Telugu Hindi display correctly and persist", async ({ page }, testInfo) => {
  await representativeDashboard(page);
  await page.goto("/admin");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  const language = page.getByRole("combobox", { name: "Display language" });
  const optionText = await language.textContent();
  expect(optionText).not.toContain("?");
  expect(optionText).toContain("TE");
  expect(optionText).toContain("HI");
  for (const [code, title, profit, script] of [["te", "వ్యాపార డాష్‌బోర్డ్", "నిర్వహణ లాభం", /[\u0C00-\u0C7F]/], ["hi", "व्यापार डैशबोर्ड", "परिचालन लाभ", /[\u0900-\u097F]/]] as const) {
    await language.selectOption(code);
    await expect(page.getByTestId("admin-section-title")).toHaveText(title);
    await expect(page.getByTestId("kpi-net-operating-profit")).toContainText(profit);
    expect(await page.getByTestId("dashboard-period-filter").locator("option:checked").textContent()).toMatch(script);
    const audit = await layout(page);
    expect(audit.scrollWidth).toBeLessThanOrEqual(audit.width);
    expect(audit.overlaps).toEqual([]);
    expect(audit.tabOverflow).toEqual([]);
    if (testInfo.project.name === "desktop") expect(audit.clippedTables).toEqual([]);
    await page.screenshot({ path: testInfo.outputPath(`master-${code}.png`), fullPage: testInfo.project.name !== "desktop", animations: "disabled" });
    await page.reload();
    await expect(language).toHaveValue(code);
    await expect(page.getByTestId("admin-section-title")).toHaveText(title);
  }
  await language.selectOption("en");
  await expect(page.getByTestId("admin-section-title")).toHaveText("Business Dashboard");
});

test("monthly and custom controls show the complete selected range", async ({ page }) => {
  await representativeDashboard(page);
  await page.goto("/admin");
  const range = page.getByTestId("dashboard-period-filter").locator("option:checked");
  await expect(range).toHaveText("01 Nov 26 - 30 Nov 26");
  await page.getByTestId("dashboard-period-filter").selectOption("custom");
  await page.route("**/api/admin/dashboard-report**", (route) => route.fulfill({ json: { ...reportFixture, period: "custom", start_date: "2026-12-05", end_date: "2026-12-22", revenue_ex_tax: 0, gross_profit: 0, cogs: 0, costs_complete: true, operating_expenses: 0, net_operating_profit: 0, margin_pct: null, categories: [], daily: [], payments: { cash: 0, upi: 0, card: 0 }, unavailable_metrics: [] } }));
  await page.getByTestId("dashboard-end-date").fill("2026-12-22");
  await page.getByTestId("dashboard-start-date").fill("2026-12-05");
  await expect(range).toHaveText("05 Dec 26 - 22 Dec 26");
});
