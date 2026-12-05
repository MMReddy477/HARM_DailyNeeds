import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, CalendarCheck, CalendarDays, Layers, Package, Plus, ReceiptText, ShoppingCart, TrendingUp, Users, Wallet } from "lucide-react";
import { apiGet } from "@/lib/api";
import { useAdminTranslation } from "@/lib/adminI18n";
import { dashboardMoney, dashboardReportPath } from "@/lib/dashboard";
import { CategoryProfitability, CompactSalesTarget, InventoryAndAlerts, OutstandingBalances, PaymentSummary } from "./CompactOverviewPanels";
import { type DailyClose, type DashboardReport, type LedgerEntry, type LedgerPage, type StoreSettings } from "@/lib/types";

const PERIODS = [{ value: "today", label: "Daily" }, { value: "this_week", label: "Weekly" }, { value: "this_month", label: "Monthly" }, { value: "custom", label: "Custom" }];
const dateText = (value: string, locale: string) => new Intl.DateTimeFormat(locale, { day: "2-digit", month: "short", year: "2-digit", timeZone: "UTC" }).format(new Date(`${value}T00:00:00Z`));

function State({ loading, error, retry, empty = "No recorded activity." }: { loading: boolean; error: boolean; retry: () => void; empty?: string }) {
  const { t } = useAdminTranslation();
  if (loading) return <div className="master-skeleton" role="status" aria-label="Loading data"><span /><span /><span /></div>;
  if (error) return <div className="master-empty" role="alert">{t("Data could not be loaded.")}<button type="button" onClick={retry}>{t("Retry")}</button></div>;
  return <p className="master-empty">{t(empty)}</p>;
}

export default function BusinessOverview({ onNavigate }: { onNavigate?: (section: string) => void }) {
  const navigate = useNavigate();
  const { language, t } = useAdminTranslation();
  const locale = language === "te" ? "te-IN" : language === "hi" ? "hi-IN" : "en-IN";
  const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(new Date());
  const [period, setPeriod] = useState("this_month");
  const [category, setCategory] = useState("");
  const [start, setStart] = useState(today.slice(0, 8) + "01");
  const [end, setEnd] = useState(today);
  const [scope] = useState(() => window.localStorage.getItem("harm-admin-data-scope-v2") ?? "business");
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => { setSlot(document.getElementById("dashboard-header-filters")); }, []);
  const report = useQuery({ queryKey: ["admin-dashboard-report", "master", period, period === "custom" ? start : "", period === "custom" ? end : "", category, scope], queryFn: () => apiGet<DashboardReport>(dashboardReportPath(period, start, end, category, scope === "demo", scope === "business")), refetchInterval: 30_000 });
  const settings = useQuery({ queryKey: ["admin-settings"], queryFn: () => apiGet<StoreSettings>("/settings") });
  const closing = useQuery({ queryKey: ["admin-closing-preview", today], queryFn: () => apiGet<DailyClose>(`/admin/closing?date=${today}`) });
  const r = report.isError ? undefined : report.data;
  const recent = useQuery({ queryKey: ["admin-dashboard-recent-ledger", scope, r?.start_date, r?.end_date, category], enabled: Boolean(r), queryFn: () => apiGet<LedgerPage>(`/admin/ledger?page=1&page_size=4&start_date=${r!.start_date}&end_date=${r!.end_date}${category ? `&category=${encodeURIComponent(category)}` : ""}${scope === "demo" ? "&demo_only=true" : scope === "business" ? "&exclude_demo=true" : ""}`) });
  const label = PERIODS.find((item) => item.value === period)!.label;
  const go = (target: string) => onNavigate ? onNavigate(target) : navigate(`/admin/${target}`);
  const money = (value: number | null | undefined) => value == null || !Number.isFinite(value) ? t("Unavailable") : dashboardMoney(value);
  const dateLabel = (value: string) => dateText(value, locale);
  const retry = () => void report.refetch();
  const asOf = r?.customer_dues_as_of ?? (r?.end_date && r.end_date < today ? r.end_date : today);
  const net = r?.costs_complete === true ? r.net_operating_profit : null;
  const profitUnavailable = Boolean(r && (r.costs_complete !== true || net == null));
  const cards = [
    { label: "Net Sales (excl. GST)", value: r?.revenue_ex_tax, icon: ShoppingCart, id: "kpi-total-sales", hint: r?.revenue_change_pct != null ? `${r.revenue_change_pct >= 0 ? "+" : ""}${r.revenue_change_pct.toFixed(1)}% ${t("vs previous period")}` : t(label), destination: "reports" },
    { label: "Operating Profit", value: net, icon: TrendingUp, id: "kpi-net-operating-profit", hint: profitUnavailable ? t("Incomplete costs or unallocated expenses.") : r?.margin_pct != null ? `${t("Margin")}: ${r.margin_pct.toFixed(2)}%` : t("After operating expenses"), destination: "reports" },
    { label: "Payments Collected", value: r?.collections_complete === true ? r.payments_collected : null, icon: Wallet, id: "kpi-payments-collected", hint: t("By payment date · includes GST"), destination: "ledger" },
    { label: "Customer Dues", value: r?.customer_receipts_available === true ? r.customer_dues : null, icon: Users, id: "kpi-customer-dues", hint: `${t("Outstanding as of")} ${dateLabel(asOf)}`, destination: "customers" },
  ];
  const dateRange = r ? period === "today" ? dateLabel(r.end_date) : `${dateLabel(r.start_date)} - ${dateLabel(r.end_date)}` : t(label);
  const periods = <div className="step-one-periods" role="group" aria-label="Summary period">{PERIODS.map((item) => <button type="button" key={item.value} data-testid={`dashboard-period-${item.value}`} aria-pressed={period === item.value} onClick={() => setPeriod(item.value)}>{t(item.label)}</button>)}</div>;
  const filters = <div className="master-header-filters"><label><Layers aria-hidden="true" /><select aria-label="Business category" data-testid="dashboard-category-filter" value={category} onChange={(e) => setCategory(e.target.value)}><option value="">{t("All Categories")}</option>{Array.from(new Set(["Stationery", "Services", "Gift Shop", "Milk & Dairy", ...(r?.available_categories ?? []), ...(category ? [category] : [])])).map((name) => <option value={name} key={name}>{t(name)}</option>)}</select></label><label className="master-date-filter"><CalendarDays aria-hidden="true" /><select aria-label="Reporting date range" data-testid="dashboard-period-filter" value={period} onChange={(e) => setPeriod(e.target.value)}>{PERIODS.map((item) => <option value={item.value} key={item.value}>{item.value === period && r ? dateRange : t(item.label)}</option>)}</select></label>{period === "custom" ? <div className="master-custom-dates"><input type="date" aria-label="Report start date" data-testid="dashboard-start-date" max={end} value={start} onChange={(e) => setStart(e.target.value)} /><input type="date" aria-label="Report end date" data-testid="dashboard-end-date" min={start} value={end} onChange={(e) => setEnd(e.target.value)} /></div> : null}</div>;
  const notices = <div className="master-period-notes">{report.isError || profitUnavailable ? <span className="master-data-warning" role="alert" data-testid="dashboard-financial-warning"><AlertTriangle /><button type="button" onClick={report.isError ? retry : () => go("reports")}>{t(report.isError ? "Retry" : "Review costs")}</button></span> : null}{scope === "demo" || scope === "all" && r?.contains_demo_data ? <span className="master-demo-note" data-testid="dashboard-demo-note">{t(scope === "demo" ? "Demo records" : "Includes demo records")}</span> : null}</div>;
  const pnl = r ? [
    { label: "Net Sales (excl. GST)", value: r.revenue_ex_tax, id: "pnl-sales" },
    { label: "Cost of Goods Sold", value: r.cogs, id: "pnl-cogs", cost: true },
    { label: "Gross Profit", value: r.costs_complete ? r.gross_profit : null, id: "pnl-gross-profit", emphasis: true },
    { label: "Operating Expenses", value: r.operating_expenses, id: "pnl-operating-expenses", cost: true },
    { label: "Operating Profit", value: net, id: "pnl-operating-profit", emphasis: true },
  ] : [];
  const configuredTarget = period === "today" ? settings.data?.daily_sales_target : period === "this_week" ? settings.data?.weekly_sales_target : period === "this_month" ? settings.data?.monthly_sales_target : 0;
  const target = category ? undefined : configuredTarget;
  const actualCash = closing.data?.actual_counted_cash;
  const expectedCash = closing.data?.expected_cash_available === true ? closing.data.expected_closing_cash : null;
  const difference = actualCash != null && expectedCash != null ? actualCash - expectedCash : null;

  const ledgerCategory = (entry: LedgerEntry) => {
    const categories = entry.details?.categories;
    if (Array.isArray(categories)) return categories.filter((name): name is string => typeof name === "string").join(", ") || "-";
    const value = entry.details?.business_category ?? entry.details?.category;
    return typeof value === "string" && value ? value : "-";
  };

  return <div className="command-dashboard master-dashboard action-dashboard compact-dashboard" data-testid="dashboard-root">
    {slot ? createPortal(filters, slot) : filters}
    <div className="compact-dashboard-toolbar">
      {periods}
      <nav className="action-dashboard-actions" data-testid="dashboard-quick-actions" aria-label="Dashboard actions">{[
      { label: "New Bill", target: "pos", icon: Plus }, { label: "Add Purchase", target: "purchases", icon: Package }, { label: "Add Expense", target: "expenses", icon: Wallet }, { label: "Daily Closing", target: "closing", icon: CalendarCheck }, { label: "View Reports", target: "reports", icon: Layers },
    ].map((item) => <button type="button" key={item.target} onClick={() => go(item.target)}><item.icon />{t(item.label)}</button>)}</nav>
      <details className="compact-data-details"><summary aria-label="Dashboard data notes" title={t("Data sources")}>{scope === "demo" ? t("Demo records") : scope === "all" ? t("Mixed data") : "i"}</summary><div>{notices}{r?.customer_receipts_available !== true ? <p>{t("Customer dues are unavailable: customer-payment records could not be verified.")}</p> : null}{closing.data?.opening_cash_recorded !== true ? <p>{t("Expected drawer cash requires a recorded opening balance.")}</p> : null}<button type="button" onClick={() => go("settings")}>{t("Settings")}</button></div></details>
    </div>
    <section className="master-summary" aria-label="Business financial summary" data-testid="dashboard-summary"><div className="step-one-cards">{cards.map((card) => <button type="button" className="step-one-card action-kpi" data-testid={card.id} key={card.id} onClick={() => go(card.destination)}><span className="compact-kpi-icon"><card.icon aria-hidden="true" /></span><span className="step-one-card-label">{t(card.label)}</span>{report.isLoading ? <span className="step-one-loading" aria-label={`Loading ${t(card.label)}`} /> : <strong className={card.value == null ? "unavailable" : card.value < 0 ? "negative" : undefined}>{money(card.value)}</strong>}<span className="step-one-card-note">{card.hint}</span></button>)}</div></section>
    <div className="compact-finance-row">
      <section className="master-panel master-profit-loss action-profit-loss" data-testid="dashboard-profit-loss"><h2><ReceiptText />{t("Profit & Loss")} <small>{t(label)}</small></h2>{!r ? <State loading={report.isLoading} error={report.isError} retry={retry} /> : <><dl>{pnl.map((row) => <div key={row.id} data-testid={row.id} className={row.emphasis ? "profit-highlight" : ""}><dt>{t(row.label)}</dt><dd className={row.cost && row.value ? "negative" : undefined}>{row.cost && row.value != null && row.value > 0 ? "−" : ""}{money(row.value)}</dd></div>)}<div><dt>{t("Profit Margin")}</dt><dd>{net != null && r.margin_pct != null ? `${r.margin_pct.toFixed(1)}%` : t("Unavailable")}</dd></div></dl>{profitUnavailable ? <p className="action-cost-warning" role="status">{t("Incomplete costs or unallocated expenses.")}</p> : null}</>}</section>
      <CompactSalesTarget sales={r?.revenue_ex_tax} target={target} loading={report.isLoading || settings.isLoading} failed={report.isError || settings.isError} category={Boolean(category)} label={label} onManage={() => go("settings")} />
      <section className="master-panel action-cash" data-testid="dashboard-cash-closing"><div className="master-panel-heading"><h2><Wallet />{t("Daily Cash Closing")}</h2><button type="button" onClick={() => go("closing")}>{t("Open closing")}</button></div><p className="action-panel-note">{dateLabel(today)} · {t("Store-wide")}</p>{closing.isLoading || closing.isError ? <State loading={closing.isLoading} error={closing.isError} retry={() => void closing.refetch()} /> : <dl><div><dt>{t("Expected drawer cash")}</dt><dd title={closing.data?.opening_cash_recorded ? undefined : t("Record opening cash in Daily Closing")}>{money(expectedCash)}</dd></div><div><dt>{t("Actual cash counted")}</dt><dd>{actualCash == null ? t("Not counted") : money(actualCash)}</dd></div><div className="action-cash-difference"><dt>{t("Difference")}</dt><dd className={difference != null && difference !== 0 ? "negative" : undefined}>{actualCash == null ? t("Not counted") : money(difference)}</dd></div><div className="action-upi-row"><dt>{t("UPI collected today")}<small>{t("Separate from drawer cash")}</small></dt><dd>{money(closing.data?.upi_collections)}</dd></div></dl>}</section>
    </div>
    <div className="compact-business-row">
      <CategoryProfitability report={r} onReports={() => go("reports")} />
      <InventoryAndAlerts report={r} onNavigate={go} />
      <PaymentSummary report={r} />
    </div>
    <div className="compact-bottom-row">
      <OutstandingBalances report={r} asOf={dateLabel(asOf)} onCustomers={() => go("customers")} />
      <section className={`master-panel master-recent action-recent compact-recent ${recent.data?.items.length ? "" : "is-empty"}`} data-testid="dashboard-recent-transactions"><div className="master-panel-heading"><h2><ReceiptText />{t("Recent Transactions")}</h2><button type="button" onClick={() => go("ledger")}>{t("View All")}</button></div>{recent.data?.items.length ? <div className="master-table-wrap" role="region" aria-label="Recent transactions table" tabIndex={0}><table><thead><tr><th>{t("Date & Time")}</th><th>{t("Type")}</th><th>{t("Category")}</th><th>{t("Description")}</th><th>{t("Payment")}</th><th>{t("Amount")}</th></tr></thead><tbody>{recent.data.items.slice(0, 4).map((entry) => <tr key={`${entry.source}-${entry.id}`}><td>{new Date(entry.created_at).toLocaleString(locale, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" })}</td><td><span className={`master-transaction-type ${entry.amount < 0 ? "type-outgoing" : "type-incoming"}`}>{t(entry.transaction_type === "retail_sale" || entry.transaction_type === "sale" ? "Sale" : entry.transaction_type === "inventory_purchase" ? "Purchase" : entry.transaction_type === "operating_expense" ? "Expense" : entry.transaction_type === "customer-payment" ? "Customer payment" : entry.transaction_type.replaceAll("_", " "))}</span></td><td title={ledgerCategory(entry)}>{ledgerCategory(entry)}</td><td><details className="compact-transaction-detail"><summary title={entry.description}>{entry.description.split(" ").slice(0, 3).join(" ") || entry.reference || t("Transaction")}</summary><div>{entry.description || entry.reference || t("Transaction")}</div></details></td><td>{t(entry.payment_method === "cash" ? "Cash" : entry.payment_method === "card" ? "Card" : entry.payment_method.toUpperCase())}</td><td className={entry.amount < 0 ? "negative" : "positive"}>{entry.amount > 0 ? "+" : ""}{money(entry.amount)}</td></tr>)}</tbody></table></div> : <State loading={recent.isLoading || report.isLoading} error={recent.isError || report.isError} retry={() => void recent.refetch()} empty="No transactions for this period" />}</section>
    </div>
    <span className="sr-only" data-testid="dashboard-period-label">{label} - {r?.start_date} - {r?.end_date}</span>
  </div>;
}
