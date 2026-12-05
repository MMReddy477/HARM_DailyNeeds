import { expect, test } from "@playwright/test";
import { representativeDashboard } from "../fixtures/representative-dashboard";

test("target amounts and panels stay contained on short desktop screens", async ({ page }, testInfo) => {
  test.setTimeout(60_000);
  test.skip(testInfo.project.name !== "desktop", "Desktop height sweep only");
  await representativeDashboard(page);
  await page.goto("/admin");
  await expect(page.getByTestId("kpi-total-sales")).toContainText("4,86,250");
  const audits = [];
  for (const [width, height] of [[1366, 768], [1440, 900], [1536, 864], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    for (const language of ["en", "te", "hi"]) {
      await page.getByRole("combobox", { name: "Display language" }).selectOption(language);
      await page.clock.runFor(100);
      const audit = await page.evaluate(() => {
        const clipped = [];
        for (const panel of document.querySelectorAll(".master-panel, .master-target-panel")) {
          const box = panel.getBoundingClientRect();
          for (const item of panel.querySelectorAll("h2, dt, dd, .compact-target-ring")) {
            const child = item.getBoundingClientRect();
            if (child.bottom > box.bottom + 1 || child.right > box.right + 1 || child.left < box.left - 1) clipped.push({ panel: panel.getAttribute("data-testid"), text: item.textContent?.slice(0, 60), bottom: child.bottom, panelBottom: box.bottom });
          }
        }
        return { width: window.innerWidth, height: window.innerHeight, clipped, scrollWidth: document.documentElement.scrollWidth, scrollHeight: document.documentElement.scrollHeight };
      });
      audits.push({ ...audit, language });
      expect(audit.clipped, `${width} x ${height} / ${language}`).toEqual([]);
      expect(audit.scrollWidth).toBeLessThanOrEqual(width);
      if (height >= 700) expect(audit.scrollHeight).toBeLessThanOrEqual(height);
      if (language === "en") await page.screenshot({ path: testInfo.outputPath(`desktop-${width}x${height}.png`), fullPage: height < 700, animations: "disabled" });
    }
  }
  await testInfo.attach("desktop-height-audit", { body: JSON.stringify(audits), contentType: "application/json" });
});
