import { inr, type DashboardReport, type Product } from "./types";

/** Match the dashboard's financial columns with consistent INR paise precision. */
export function dashboardMoney(value: number): string {
  const formatted = inr(value);
  if (formatted === "Unavailable") return formatted;
  return formatted.includes(".") ? formatted.replace(/\.(\d)$/, (_match, digit: string) => `.${digit}0`) : `${formatted}.00`;
}

export function groupDashboardTrend(days: DashboardReport["daily"], interval: "daily" | "weekly" | "monthly", locale = "en-IN") {
  const groups = new Map<string, { label: string; sales: number; profit: number | null }>();
  for (const day of days) {
    const date = new Date(`${day.date}T00:00:00Z`);
    if (interval === "weekly") date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
    const key = interval === "monthly" ? day.date.slice(0, 7) : interval === "weekly" ? date.toISOString().slice(0, 10) : day.date;
    const label = interval === "monthly" ? new Intl.DateTimeFormat(locale, { month: "short", year: "2-digit", timeZone: "UTC" }).format(date) : new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "UTC" }).format(date);
    const point = groups.get(key) ?? { label, sales: 0, profit: 0 };
    point.sales += day.sales;
    point.profit = point.profit == null || day.profit == null ? null : point.profit + day.profit;
    groups.set(key, point);
  }
  return [...groups.values()];
}

export function dashboardReportPath(
  period: string,
  startDate: string,
  endDate: string,
  category: string,
  demoOnly = false,
  excludeDemo = false,
): string {
  const params = new URLSearchParams({ period });
  if (period === "custom" && startDate && endDate) {
    params.set("start_date", startDate);
    params.set("end_date", endDate);
  }
  if (category) params.set("category", category);
  if (demoOnly) params.set("demo_only", "true");
  else if (excludeDemo) params.set("exclude_demo", "true");
  return `/admin/dashboard-report?${params.toString()}`;
}

export function periodChangeLabel(value: number | null): string {
  if (value === null) return "No previous-period baseline";
  return `${value >= 0 ? "+" : ""}${value}% vs previous period`;
}



export function purchasePlan(products: Product[]) {
  return products.filter((product) => product.available && Number.isFinite(product.stock)).flatMap((product) => {
    const stock = Math.max(0, Math.floor(product.stock));
    const reorder = Number.isFinite(product.reorder_level) && product.reorder_level > 0 ? product.reorder_level : 5;
    const safety = Number.isFinite(product.safety_stock) && product.safety_stock > 0 ? product.safety_stock : 0;
    const minimum = Math.max(reorder, safety);
    if (stock > minimum) return [];
    const maximum = Number.isFinite(product.max_stock) ? product.max_stock : 0;
    const target = Math.max(minimum + 1, maximum);
    return [{ productId: product.id, name: product.name, stock, minimum, suggestedQuantity: Math.ceil(target - stock), unitCost: Number.isFinite(product.cost_price) && product.cost_price > 0 ? product.cost_price : null }];
  }).sort((left, right) => left.stock - right.stock || left.name.localeCompare(right.name));
}

export type PurchaseDraft = { productId: string; quantity: number; costTotal?: number };
