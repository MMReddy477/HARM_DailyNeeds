export const reportFixture = {
  period: "today",
  start_date: "2026-11-30",
  end_date: "2026-11-30",
  previous_start_date: "2026-11-29",
  previous_end_date: "2026-11-29",
  category: null,
  revenue_ex_tax: 100,
  revenue_incl_tax: 118,
  gross_profit: 40,
  cogs: 60,
  margin_pct: 40,
  gross_margin_pct: 40,
  operating_expenses: 0,
  net_operating_profit: 40,
  transaction_count: 1,
  tax_collected: 18,
  payments: { cash: 118, upi: 0, card: 0, credit: 0 },
  payments_collected: 118, collections_complete: true,
  customer_dues: null, customer_dues_as_of: "2026-11-30", customer_receipts_available: false,
  inventory_item_count: 2,
  category_profitability: [
    { key: "stationery", category: "Stationery", sales: 90, profit: 35, margin_pct: 38.89, kind: "category" },
    { key: "xerox", category: "Xerox", sales: 10, profit: 5, margin_pct: 50, kind: "category" },
    { key: "gifts", category: "Gifts", sales: 0, profit: 0, margin_pct: null, kind: "category" },
    { key: "milk", category: "Milk", sales: 0, profit: 0, margin_pct: null, kind: "category" },
    { key: "total", category: "Total", sales: 100, profit: 40, margin_pct: 40, kind: "total" },
  ],
  inventory_value: 250,
  costs_complete: true,
  missing_cost_count: 0,
  inventory_value_complete: true,
  inventory_missing_cost_count: 0,
  low_stock_count: 1,
  out_of_stock_count: 0,
  expired_count: 0,
  expiring_count: 0,
  pending_print_orders: 0,
  previous_revenue_ex_tax: 50,
  previous_gross_profit: 20,
  previous_operating_expenses: 0,
  previous_net_operating_profit: 20,
  expense_change_pct: null,
  revenue_change_pct: 100,
  profit_change_pct: 100,
  net_profit_change_pct: 100,
  daily: [{ date: "2026-11-30", sales: 100, gross_profit: 40, operating_expenses: 0, profit: 40 }],
  hourly_sales: [{ hour: "10:00", sales: 100 }],
  categories: [
    { category: "Stationery", sales: 90, profit: 35 },
    { category: "Services", sales: 10, profit: 5 },
  ],
  business_divisions: [
    { division: "Stationery", sales: 90, profit: 35, categories: [{ category: "Stationery", sales: 90 }] },
    { division: "Xerox", sales: 10, profit: 5, categories: [{ category: "Services", sales: 10 }] },
  ],
  available_categories: ["Stationery", "Services"],
  top_products: [{ name: "Notebook", quantity: 1, sales: 100, profit: 40 }],
  top_selling: [{ name: "Notebook", quantity: 1, sales: 100, profit: 40 }],
  estimated_profit: true,
  unavailable_metrics: ["Operating expenses"],
};

export async function mockAdminDashboard(page: import("@playwright/test").Page) {
  await page.addInitScript(() => { if (window.localStorage.getItem("harm-admin-dark-v4") == null) window.localStorage.setItem("harm-admin-dark-v4", "false"); });
  const reportRequests: string[] = [];
  const product = (id: string, name: string, stock: number, reorder_level: number) => ({
    id, name, category: "Stationery", subcategory: "", brand: "", price: 20, unit: "pcs",
    image: "", description: "", stock, is_best_seller: false, is_new: false, available: true,
    cost_price: 10, reorder_level, max_stock: 50, safety_stock: 2, supplier_lead_time_days: 3,
    expiry_date: "", created_at: "", updated_at: "",
  });
  await page.route("**/api/auth/me", (route) =>
    route.fulfill({ json: { email: "owner@example.com", role: "super_admin" } }),
  );
  await page.route("**/api/admin/overview", (route) =>
    route.fulfill({
      json: {
        today_sales: 100,
        today_profit: 40,
        month_revenue: 100,
        month_profit: 40,
        total_products: 1,
        inventory_value: 250,
        products_sold_today: 1,
        customers_served: 1,
        low_stock_count: 1,
        out_of_stock_count: 0,
        today_commission: 0,
        month_commission: 0,
        transfer_count: 0,
        daily: [],
        monthly: [],
        categories: [],
        gift_categories: [],
        top_products: [],
        notices: [],
        bills_today: 1,
        units: [],
        payments: { cash: 100, upi: 0, card: 0 },
        activity: [],
        snapshot: [],
        best_product: "",
        worst_product: "",
      },
    }),
  );
  await page.route("**/api/admin/dashboard-report**", (route) => {
    const url = route.request().url();
    reportRequests.push(url);
    const period = new URL(url).searchParams.get("period");
    const data = period === "this_week"
      ? { ...reportFixture, net_operating_profit: 80, net_profit_change_pct: 25 }
      : period === "this_month"
        ? { ...reportFixture, net_operating_profit: 90, net_profit_change_pct: 30 }
        : reportFixture;
    return route.fulfill({ json: data });
  });
  await page.route("**/api/products?*", (route) =>
    route.fulfill({ json: [product("low-pencil", "Pencil", 2, 5), product("empty-notebook", "Notebook", 0, 4)] }),
  );
  await page.route("**/api/settings", (route) => route.fulfill({ json: { rates: {}, tax_percent: 0, daily_sales_target: 1000, monthly_sales_target: 2000 } }));
  await page.route("**/api/admin/expenses", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/purchases", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/reports", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/admin/alerts**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/admin/ledger**", (route) =>
    route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 50 } }),
  );
  await page.route("**/api/admin/closing**", (route) =>
    route.fulfill({
      json: {
        date: "2026-11-30", status: "open", opening_cash: null, opening_cash_recorded: false, cash_sales: null,
        cash_sales_complete: false, expected_cash_available: false, unknown_payment_count: 0, upi_collections: 0,
        cash_expenses: 0, expected_closing_cash: null, actual_counted_cash: null, cash_difference: null,
        total_sales: 100, gross_profit: 40, operating_expenses: 0, net_operating_profit: 40,
        approved_by: "", approved_at: null, audit_history: [], limitations: [],
      },
    }),
  );
  return reportRequests;
}

