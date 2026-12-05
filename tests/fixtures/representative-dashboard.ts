import { mockAdminDashboard, reportFixture } from "./admin-dashboard";

export async function representativeDashboard(page: import("@playwright/test").Page) {
  await mockAdminDashboard(page);
  await page.addInitScript(() => window.localStorage.setItem("harm-admin-dark-v4", "true"));
  await page.clock.install({ time: new Date("2026-11-29T04:30:00Z") });
  const divisions = [
    { division: "Stationery", sales: 166000, profit: 60000, categories: [{ category: "Stationery", sales: 166000 }] },
    { division: "Milk", sales: 174600, profit: 26190, categories: [{ category: "Milk & Dairy", sales: 174600 }] },
    { division: "Xerox", sales: 61500, profit: 24600, categories: [{ category: "Services", sales: 61500 }] },
    { division: "Gifts", sales: 48000, profit: 17000, categories: [{ category: "Gift Shop", sales: 48000 }] },
    { division: "Daily Needs", sales: 32000, profit: 12530, categories: [{ category: "Daily Needs", sales: 32000 }] },
    { division: "Money Transfer Commission", sales: 4150, profit: 3460, categories: [{ category: "Money Transfer", sales: 4150 }] },
  ];
  await page.route("**/api/admin/dashboard-report**", (route) => {
    const period = new URL(route.request().url()).searchParams.get("period");
    const monthly = period === "this_month" || period === "custom";
    const weekly = period === "this_week";
    const sales = monthly ? 486250 : weekly ? 87500 : 12500;
    const gross = monthly ? 143780 : weekly ? 26500 : 4080;
    const expenses = monthly ? 51320 : weekly ? 6500 : 1335;
    const net = gross - expenses;
    return route.fulfill({ json: {
      ...reportFixture, period, start_date: monthly ? "2026-11-01" : weekly ? "2026-11-23" : "2026-11-29", end_date: monthly ? "2026-11-30" : "2026-11-29",
      revenue_ex_tax: sales, revenue_incl_tax: sales * 1.18, gross_profit: gross, cogs: sales - gross,
      operating_expenses: expenses, net_operating_profit: net, margin_pct: net / sales * 100,
      gross_margin_pct: gross / sales * 100, transaction_count: monthly ? 3482 : weekly ? 540 : 124,
      revenue_change_pct: 12.8, profit_change_pct: 14.2, net_profit_change_pct: 16.5, expense_change_pct: 6.1,
      inventory_value: 253500, low_stock_count: 4, out_of_stock_count: 0, expiring_count: 5,
      tax_collected: sales * 0.18, payments: { cash: sales * 0.5, upi: sales * 0.5, card: sales * 0.18, credit: 0, unknown: 0 },
      payments_collected: sales * 1.18, collections_complete: true,
      customer_dues: 2400, customer_receipts_available: true, inventory_item_count: 55,
      category_profitability: [
        ...["Stationery", "Xerox", "Gifts", "Milk", "Other"].map((name, index) => ({ key: name.toLowerCase(), category: name, sales: sales * [0.4, 0.18, 0.14, 0.2, 0.08][index], profit: gross * [0.4, 0.18, 0.14, 0.2, 0.08][index], margin_pct: gross / sales * 100, kind: "category" })),
        { key: "shared", category: "Shared / unallocated", sales: 0, profit: -expenses, margin_pct: null, kind: "shared" },
        { key: "total", category: "Total", sales, profit: net, margin_pct: net / sales * 100, kind: "total" },
      ],
      daily: Array.from({ length: monthly ? 29 : 7 }, (_, index) => ({ date: `2026-11-${String(index + 1).padStart(2, "0")}`, sales: 10000 + index * 750, gross_profit: 3500 + index * 250, operating_expenses: 850, profit: 2650 + index * 250 })),
      business_divisions: divisions, contains_demo_data: true,
      categories: divisions.map((item) => ({ category: item.categories[0].category, sales: item.sales, profit: item.profit, allocated_expenses: 2000, net_operating_profit: item.profit - 2000, margin_pct: (item.profit - 2000) / item.sales * 100 })),
      top_selling: [
        { name: "Classmate Long Book 172 Pages — Pack of 6", quantity: 124, sales: 44640, profit: 12499 },
        { name: "Casio fx-991CW Scientific Calculator", quantity: 18, sales: 32400, profit: 8100 },
        { name: "A4 Copier Paper 75 GSM — 500 Sheet Ream", quantity: 70, sales: 21000, profit: 5250 },
      ],
      unavailable_metrics: [],
    } });
  });
  await page.route("**/api/settings", (route) => route.fulfill({ json: { rates: {}, tax_percent: 18, daily_sales_target: 15000, monthly_sales_target: 500000 } }));
  const items = [
    { id: "milk", name: "Toned Milk Packet 500ml", stock: 3, reorder_level: 10, max_stock: 40, price: 28, cost_price: 22 },
    { id: "calculator", name: "Casio fx-991CW Scientific Calculator", stock: 5, reorder_level: 10, max_stock: 20, price: 1800, cost_price: 1500 },
    { id: "paper", name: "A4 Xerox Paper — 500 Sheet Copier Ream", stock: 12, reorder_level: 20, max_stock: 50, price: 300, cost_price: 250 },
    { id: "pen", name: "Blue Ball Pen — School & Office Supplies", stock: 18, reorder_level: 50, max_stock: 100, price: 10, cost_price: 6 },
  ].map((item) => ({ ...item, available: true, category: "Stationery", subcategory: "", brand: "", unit: "pcs", image: "", description: "", is_best_seller: false, is_new: false, safety_stock: 2, supplier_lead_time_days: 3, expiry_date: "", created_at: "", updated_at: "" }));
  await page.route("**/api/products?*", (route) => route.fulfill({ json: items }));
  await page.route("**/api/admin/alerts**", (route) => route.fulfill({ json: Array.from({ length: 3 }, (_, index) => ({ id: `slow-${index}`, kind: "slow_moving", acknowledged: false })) }));
  await page.route("**/api/admin/ledger**", (route) => route.fulfill({ json: {
    total: 5, page: 1, page_size: 5, items: Array.from({ length: 5 }, (_, index) => ({
      id: `visual-${index}`, source: "bill", reference: `DEMO-20261129-${index + 1}`, transaction_type: "retail_sale",
      description: ["Classmate Long Book 172 Pages — Pack of 6", "Xerox colour printing and spiral binding", "Casio fx-991CW Scientific Calculator", "Milk packets and daily essentials", "Gift packing and birthday return-gift bundle"][index],
      payment_method: index % 2 ? "cash" : "upi", occurred_on: "2026-11-29", created_at: "2026-11-29T04:30:00Z", customer: "DEMO Walk-in Customer", supplier: "", amount: 360 + index * 250,
      details: { categories: ["Stationery"] },
    })),
  } }));
}
