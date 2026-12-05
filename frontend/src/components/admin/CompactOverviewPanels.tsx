import { AlertTriangle, Banknote, BookOpen, CalendarDays, CreditCard, Gift, Hourglass, Layers, Milk, Package, Printer, Scale, Target, TrendingUp, Truck, UserRound, Wallet } from "lucide-react";
import { useAdminTranslation } from "@/lib/adminI18n";
import { type DashboardReport } from "@/lib/types";

import { dashboardMoney } from "@/lib/dashboard";

const formatMoney = (value: number | null | undefined) => value == null || !Number.isFinite(value) ? "Unavailable" : dashboardMoney(value);
const categoryIcons = { stationery: BookOpen, xerox: Printer, gifts: Gift, milk: Milk, other: Package };
const categoryLabels: Record<string, string> = { xerox: "Xerox & Printing", gifts: "Gifts & Fancy", milk: "Milk & Dairy" };

type ReportProps = { report?: DashboardReport };

export function CategoryProfitability({ report, onReports }: ReportProps & { onReports: () => void }) {
  const { t } = useAdminTranslation();
  const rows = report?.category_profitability;
  return <section className="master-panel compact-category" data-testid="dashboard-category-profitability">
    <h2><Layers />{t("Category-wise Profitability")}<button type="button" className="compact-info" aria-label="Category profitability calculation" title={t("Category profit includes its recorded expenses. Shared and unallocated costs appear separately so the total reconciles.")} onClick={onReports}>ⓘ</button></h2>
    {rows?.length ? <table><thead><tr><th>{t("Category")}</th><th>{t("Sales")}</th><th title={t("After category expenses; shared costs are listed separately")}>{t("Profit")}</th><th>{t("Margin")}</th></tr></thead><tbody>{rows.filter((row) => row.kind !== "total").map((row) => <tr key={row.key} className={row.kind === "shared" ? "compact-shared-row" : undefined}><td title={t(row.category)}><span className="compact-category-name" data-category={row.key}>{(() => { const Icon = categoryIcons[row.key as keyof typeof categoryIcons]; return Icon ? <Icon aria-hidden="true" /> : null; })()}{t(categoryLabels[row.key] ?? row.category)}</span></td><td>{row.kind === "shared" ? "—" : t(formatMoney(row.sales))}</td><td className={row.profit != null && row.profit < 0 ? "negative" : "positive"}>{t(formatMoney(row.profit))}</td><td>{row.margin_pct == null ? "—" : `${row.margin_pct.toFixed(1)}%`}</td></tr>)}</tbody><tfoot>{rows.filter((row) => row.kind === "total").map((row) => <tr key={row.key}><td>{t("Total")}</td><td>{t(formatMoney(row.sales))}</td><td>{t(formatMoney(row.profit))}</td><td>{row.margin_pct == null ? "—" : `${row.margin_pct.toFixed(1)}%`}</td></tr>)}</tfoot></table> : <p className="compact-empty">{t(report ? "Unavailable" : "Loading…")}</p>}
  </section>;
}

export function InventoryAndAlerts({ report, onNavigate }: ReportProps & { onNavigate: (target: string) => void }) {
  const { t } = useAdminTranslation();
  const alerts = report ? [
    { label: "Low stock", long: "Low stock products", count: report.low_stock_count + report.out_of_stock_count, icon: AlertTriangle, target: "low-stock" },
    { label: "Expiring", long: "Expiring stock", count: report.expiring_count + report.expired_count, icon: CalendarDays, target: "inventory" },
    { label: "Sale costs", long: "Missing sale costs", count: report.missing_cost_count, icon: AlertTriangle, target: "reports" },
    { label: "Print jobs", long: "Pending print jobs", count: report.pending_print_orders, icon: Printer, target: "xerox" },
  ] : [];
  return <section className="master-panel compact-inventory" data-testid="dashboard-inventory-alerts"><h2><Package />{t("Inventory & Alerts")}<small title={t("Current stock and jobs; sale costs follow the selected period.")}>{t("Current")}</small></h2>
    <dl><div data-testid="dashboard-inventory-value"><dt>{t("Inventory Value")}</dt><dd title={report?.inventory_value_complete ? undefined : t("Buying costs are missing")}>{t(formatMoney(report?.inventory_value_complete ? report.inventory_value : null))}</dd></div><div><dt>{t("Products")}</dt><dd>{report?.inventory_item_count == null ? t("Unavailable") : report.inventory_item_count}</dd></div></dl>
    <div className="compact-alert-grid">{alerts.filter((item) => item.count > 0).map((item) => <button type="button" key={item.label} onClick={() => onNavigate(item.target)} title={t(item.long)} aria-label={`${t(item.long)}: ${item.count}`}><item.icon /><span>{t(item.label)}</span><b>{item.count}</b></button>)}</div>
    {report && !alerts.some((item) => item.count > 0) ? <p className="compact-empty">{t("No alerts")}</p> : null}
    <details className="compact-alert-details"><summary>{t("All alerts")}</summary><ul>{alerts.map((item) => <li key={item.long}><button type="button" onClick={() => onNavigate(item.target)}>{t(item.long)}<b>{item.count}</b></button></li>)}</ul></details>
  </section>;
}

export function PaymentSummary({ report }: ReportProps) {
  const { t } = useAdminTranslation();
  const complete = report?.collections_complete === true;
  const total = complete ? report?.payments_collected : null;
  const rows = [{ key: "cash", label: "Cash", icon: Banknote }, { key: "upi", label: "UPI", icon: Layers }, { key: "card", label: "Card", icon: CreditCard }, ...((report?.payments.bank ?? 0) > 0 ? [{ key: "bank", label: "Bank", icon: Banknote }] : [])];
  return <section className="master-panel compact-payments" data-testid="dashboard-payments-summary"><h2><Wallet />{t("Payments Summary")}</h2><dl>{rows.map((row) => { const value = complete ? report?.payments[row.key] : null; return <div key={row.key}><dt><row.icon />{t(row.label)}</dt><dd>{t(formatMoney(value))}<small>{value != null && total != null && total > 0 ? `${(value / total * 100).toFixed(1)}%` : "—"}</small></dd></div>; })}</dl><div className="compact-payment-total" title={complete ? undefined : t("Payment methods or customer collection records are incomplete")}><span>{t("Total Collected")}</span><strong>{t(formatMoney(total))}</strong></div></section>;
}

export function OutstandingBalances({ report, asOf, onCustomers }: ReportProps & { asOf: string; onCustomers: () => void }) {
  const { t } = useAdminTranslation();
  return <section className="master-panel compact-balances" data-testid="dashboard-outstanding-balances"><h2><Scale />{t("Outstanding Balances")}<small>{asOf}</small></h2><div className="compact-balance-grid"><button type="button" onClick={onCustomers} title={t("Customer-payment records must be verified before dues are available")}><UserRound className="compact-balance-icon" aria-hidden="true" /><span>{t("Customer Dues")}</span><strong>{t(formatMoney(report?.customer_receipts_available ? report.customer_dues : null))}</strong></button><div title={t("A supplier payment ledger is not recorded in the current data source")}><Truck className="compact-balance-icon" aria-hidden="true" /><span>{t("Supplier Dues")}</span><strong>{t("Unavailable")}</strong></div></div></section>;
}

export function CompactSalesTarget({ sales, target, loading, failed, category, label, onManage }: { sales?: number; target?: number; loading: boolean; failed: boolean; category: boolean; label: string; onManage: () => void }) {
  const { t } = useAdminTranslation();
  const configured = !loading && !failed && target != null && target > 0 && !category;
  const percent = configured && sales != null ? sales / target * 100 : null;
  const percentText = percent == null ? t(loading ? "Loading…" : failed ? "Unavailable" : "Not set") : `${percent.toFixed(1)}%`;
  return <section className="master-panel compact-target" data-testid="dashboard-sales-target-progress"><h2><Target />{t("Sales Target Progress")}<button type="button" className="compact-info" aria-label="Edit sales target" title={t(category ? "Category targets are not configured." : "Edit target")} onClick={onManage}>↗</button></h2><div className="compact-target-body"><div className="compact-target-ring" role={percent == null ? undefined : "progressbar"} aria-label={`${label} sales target`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent == null ? undefined : Math.min(100, Math.max(0, percent))} aria-valuetext={percent == null ? undefined : `${percent.toFixed(1)}% of target`}><svg viewBox="0 0 120 120" aria-hidden="true"><defs><linearGradient id="compact-target-gradient" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#2ff9ac"/><stop offset="1" stopColor="#00d9e5"/></linearGradient></defs><circle cx="60" cy="60" r="49" className="compact-ring-track" /><circle cx="60" cy="60" r="49" className="compact-ring-progress" transform="rotate(-90 60 60)" pathLength="100" strokeDasharray={`${percent == null ? 0 : Math.min(100, Math.max(0, percent))} 100`} /></svg><div><strong className={percent == null ? "compact-target-unset" : undefined}>{percentText}</strong><small>{t(label)}</small></div></div><dl><div><dt><Target aria-hidden="true" />{t("Target")}</dt><dd>{configured ? t(formatMoney(target)) : t(failed ? "Unavailable" : "Not set")}</dd></div><div><dt><TrendingUp aria-hidden="true" />{t("Achieved")}</dt><dd>{t(formatMoney(sales))}</dd></div><div><dt><Hourglass aria-hidden="true" />{t(percent != null && percent > 100 ? "Above target" : "Remaining")}</dt><dd>{configured && sales != null ? t(formatMoney(Math.abs(target - sales))) : t("Unavailable")}</dd></div></dl></div></section>;
}
