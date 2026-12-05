import { describe, expect, it } from "vitest";

import { dashboardReportPath, groupDashboardTrend, periodChangeLabel, purchasePlan } from "./dashboard";
import type { Product } from "./types";

describe("dashboard report filters", () => {
  it("includes custom dates and the selected business category", () => {
    expect(dashboardReportPath("custom", "2026-03-01", "2026-03-31", "Milk & Dairy")).toBe(
      "/admin/dashboard-report?period=custom&start_date=2026-03-01&end_date=2026-03-31&category=Milk+%26+Dairy",
    );
  });

  it("does not send custom dates for a named period", () => {
    expect(dashboardReportPath("this_week", "2026-03-01", "2026-03-31", "")).toBe(
      "/admin/dashboard-report?period=this_week",
    );
  });

  it("labels missing and available comparison periods", () => {
    expect(periodChangeLabel(null)).toBe("No previous-period baseline");
    expect(periodChangeLabel(-12.5)).toBe("-12.5% vs previous period");
  });

  it("excludes demo records for the business scope", () => {
    expect(dashboardReportPath("today", "", "", "", false, true)).toContain("exclude_demo=true");
  });

  it("groups Monday-based weeks and preserves unavailable profit", () => {
    expect(groupDashboardTrend([
      { date: "2026-11-29", sales: 10, profit: 3, gross_profit: 3, operating_expenses: 0 },
      { date: "2026-11-30", sales: 20, profit: 6, gross_profit: 6, operating_expenses: 0 },
      { date: "2026-12-01", sales: 30, profit: null, gross_profit: null, operating_expenses: 0 },
    ], "weekly").map(({ sales, profit }) => ({ sales, profit }))).toEqual([{ sales: 10, profit: 3 }, { sales: 50, profit: null }]);
  });
});

describe("purchase planning", () => {
  const product = (overrides: Partial<Product> = {}) => ({
    id: "pencil", name: "Pencil", available: true, stock: 2, reorder_level: 5, safety_stock: 0, max_stock: 20, cost_price: 10,
    ...overrides,
  } as Product);

  it("restores maximum stock using the higher reorder or safety threshold", () => {
    const rows = purchasePlan([
      product({ safety_stock: 8 }),
      product({ id: "healthy", stock: 10 }),
      product({ id: "inactive", available: false, stock: 0 }),
    ]);
    expect(rows).toEqual([{ productId: "pencil", name: "Pencil", stock: 2, minimum: 8, suggestedQuantity: 18, unitCost: 10 }]);
  });

  it("suggests at least one unit at the minimum when no maximum is configured", () => {
    expect(purchasePlan([product({ stock: 5, max_stock: 0 })])[0].suggestedQuantity).toBe(1);
  });

  it("keeps zero or non-finite buying costs unavailable", () => {
    expect(purchasePlan([product({ cost_price: 0 })])[0].unitCost).toBeNull();
    expect(purchasePlan([product({ cost_price: NaN })])[0].unitCost).toBeNull();
  });
});
