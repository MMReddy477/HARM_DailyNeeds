import "@/components/admin/admin-dashboard.css";
import "@/components/admin/admin-theme.css";
import "@/components/admin/action-dashboard.css";
import "@/components/admin/compact-dashboard.css";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle, Banknote, BarChart3, Bell, Boxes, Calculator, CalendarCheck, ClipboardList, FolderTree, House, LogOut, Menu, Megaphone, Milk,
  Moon, PanelLeftClose, PanelLeftOpen, Printer, Receipt, School, Search, Settings,   ShoppingBag, ShoppingCart, Sparkles, Star, Store, Sun, Truck, Users, Wallet,
  ChevronDown,
} from "lucide-react";

import { CategoriesSection, InventorySection, ProductsSection } from "@/components/admin/CatalogSections";
import AdminQuickAdd from "@/components/admin/AdminQuickAdd";
import DashboardHome from "@/components/admin/DashboardHome";
import FinanceSections from "@/components/admin/FinanceSections";
import PosSection from "@/components/admin/PosSection";
import RateCalculator from "@/components/admin/RateCalculator";
import MilkSection from "@/components/admin/MilkSection";
import { BEVERAGE_SUBS } from "@/lib/constants";
import { BannersSection, CustomersSection } from "@/components/admin/GrowthSections";
import RevenuePanel from "@/components/admin/RevenuePanel";
import { ReportsSection, ReviewsSection, SettingsSection } from "@/components/admin/ReportsSettings";
import { KitsEditor, MoneySection, PurchasesSection, XeroxSection } from "@/components/admin/ServiceSections";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { ApiError, apiGet } from "@/lib/api";
import { endSession } from "@/lib/session";
import type { InventoryAlert, OwnerInfo } from "@/lib/types";
import { cn } from "@/lib/utils";
import { AdminLanguageContext, adminTranslate, useAdminTranslation, type AdminLanguage } from "@/lib/adminI18n";

const NAV = [
  { id: "dashboard", label: "Dashboard", icon: House },
  { id: "products", label: "Products", icon: ShoppingBag },
  { id: "categories", label: "Categories", icon: FolderTree },
  { id: "inventory", label: "Inventory", icon: Boxes },
  { id: "low-stock", label: "Low Stock Status", icon: AlertTriangle },
  { id: "purchases", label: "Purchases", icon: Truck },
  { id: "sales", label: "Sales", icon: ShoppingCart },
  { id: "expenses", label: "Expenses", icon: Wallet },
  { id: "ledger", label: "Transaction Ledger", icon: ClipboardList },
  { id: "closing", label: "Daily Closing", icon: CalendarCheck },
  { id: "pos", label: "Billing & POS", icon: Receipt },
  { id: "dairy", label: "Milk, Dairy & Drinks", icon: Milk },
  { id: "milk-subs", label: "Milk Subscriptions", icon: CalendarCheck },
  { id: "school", label: "School Supplies", icon: School },
  { id: "xerox", label: "Xerox & Printing", icon: Printer },
  { id: "rate-calculator", label: "Rate Calculator", icon: Calculator },
  { id: "money", label: "Money Transfer", icon: Banknote },
  { id: "customers", label: "Loyalty Customers", icon: Users },
  { id: "banners", label: "Festival Banners", icon: Megaphone },
  { id: "reviews", label: "Reviews", icon: Star },
  { id: "reports", label: "Reports & Analytics", icon: BarChart3 },
  { id: "alerts", label: "Manage Alerts", icon: Bell },
  { id: "recommendations", label: "Business Insights", icon: Sparkles },
  { id: "settings", label: "Settings", icon: Settings },
] as const;

function SidebarNav({ active, collapsed, onPick }: { active: string; collapsed?: boolean; onPick: (id: string) => void }) {
  const { t } = useAdminTranslation();
  const primary = ["dashboard", "sales", "inventory", "purchases", "expenses", "customers", "ledger", "xerox", "reports", "settings"];
  const labels: Record<string, string> = { sales: "Sales & Billing", inventory: "Inventory & Stock", purchases: "Purchases & Suppliers", customers: "Customers & Credit", ledger: "Payments & Accounts", xerox: "Services (Xerox/Printing)" };
  const button = (item: (typeof NAV)[number]) => <button type="button" key={item.id} onClick={() => onPick(item.id)} data-testid={`sidebar-${item.id}`} aria-current={active === item.id ? "page" : undefined} title={collapsed ? t(labels[item.id] ?? item.label) : undefined} className={cn("flex w-full items-center gap-3 rounded-xl py-2.5 text-sm font-semibold", collapsed ? "justify-center px-2" : "px-3", active === item.id ? "bg-gradient-to-r from-[#7820d7] to-[#5a18f6] text-white shadow-md" : "text-slate-200 hover:bg-white/10")}><item.icon className="size-5 shrink-0" />{collapsed ? null : <span className="flex-1 text-left">{t(labels[item.id] ?? item.label)}</span>}</button>;
  return <nav className="space-y-1 px-3" aria-label="Admin sections">{primary.map((id) => button(NAV.find((item) => item.id === id)!))}<details className="admin-more-navigation" open={!primary.includes(active) || undefined}><summary className="cursor-pointer px-3 py-2 text-xs text-slate-300">{collapsed ? "???" : t("More tools")}</summary>{NAV.filter((item) => !primary.includes(item.id)).map(button)}</details></nav>;
}

export default function AdminDashboard() {
  const { section = "dashboard" } = useParams<{ section: string }>();
  const navigate = useNavigate();
  const [mobileNav, setMobileNav] = useState(false);
  const [language, setLanguage] = useState<AdminLanguage>(() => { const value = window.localStorage.getItem("harm-admin-language"); return value === "te" || value === "hi" ? value : "en"; });
  const t = (text: string) => adminTranslate(text, language);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [darkMode, setDarkMode] = useState(() => window.localStorage.getItem("harm-admin-dark-v4") !== "false");
  const [globalSearch, setGlobalSearch] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const searchInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    document.body.dataset.adminTheme = darkMode ? "dark" : "light";
    return () => { delete document.body.dataset.adminTheme; };
  }, [darkMode]);
  useEffect(() => {
    const focusSearch = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
        requestAnimationFrame(() => searchInput.current?.focus());
      }
    };
    window.addEventListener("keydown", focusSearch);
    return () => window.removeEventListener("keydown", focusSearch);
  }, []);
  const [catFilter, setCatFilter] = useState<string | null>(null);
  const me = useQuery({ queryKey: ["auth-me"], queryFn: () => apiGet<OwnerInfo>("/auth/me"), retry: false });
  const activeAlerts = useQuery({
    queryKey: ["admin-alerts", "active"],
    queryFn: () => apiGet<InventoryAlert[]>("/admin/alerts?status=active"),
    refetchInterval: 60_000,
  });

  if (me.isError && me.error instanceof ApiError && me.error.status === 401) return <Navigate to="/admin/login" replace />;
  const unreadAlerts = (activeAlerts.data ?? []).filter((alert) => !alert.acknowledged).length;
  const current = NAV.find((n) => n.id === section) ?? NAV[0];
  const pick = (id: string) => { setMobileNav(false); setCatFilter(null); navigate(`/admin/${id}`); };

  const body = (() => {
    switch (current.id) {
      case "products": return <ProductsSection categories={catFilter ? [catFilter] : undefined} title={catFilter ?? undefined} />;
      case "categories": return <CategoriesSection onOpen={(c) => { navigate("/admin/products"); setCatFilter(c); }} />;
      case "inventory": return <InventorySection />;
      case "low-stock": return <InventorySection onlyAlerts />;
      case "sales": return <RevenuePanel />;
      case "expenses": return <FinanceSections view="expenses" />;
      case "ledger": return <FinanceSections view="ledger" />;
      case "closing": return <FinanceSections view="closing" />;
      case "alerts": return <FinanceSections view="alerts" />;
      case "recommendations": return <FinanceSections view="recommendations" />;
      case "pos": return <PosSection />;
      case "dairy": return <ProductsSection match={(p) => p.category === "Milk & Dairy" || (p.category === "Daily Needs" && BEVERAGE_SUBS.includes(p.subcategory))} title="Milk, Dairy & Drinks" />;
      case "milk-subs": return <MilkSection />;
      case "school": return <div className="space-y-8"><ProductsSection categories={["Stationery", "Note Books"]} title="School Supplies" /><KitsEditor /></div>;
      case "xerox": return <XeroxSection />;
      case "rate-calculator": return <RateCalculator />;
      case "purchases": return <PurchasesSection />;
      case "money": return <MoneySection />;
      case "customers": return <CustomersSection />;
      case "banners": return <BannersSection />;
      case "reviews": return <ReviewsSection />;
      case "reports": return <ReportsSection />;
      case "settings": return <SettingsSection />;
      default: return <DashboardHome onNavigate={pick} />;
    }
  })();

  const brand = (
    <div className="flex items-center gap-3 px-5 py-5">
      {current.id === "dashboard" ? <img src="/brand/harm-gold-bag.svg" className="compact-brand-bag" alt="" width="52" height="60" /> : <ShoppingBag className="size-12 shrink-0 text-[#F5C84C]" strokeWidth={1.7} />}
      <div className="leading-tight"><p className="text-2xl font-extrabold tracking-wide text-white">H.A.R.M</p><p className="mt-1 text-base font-bold text-white">Daily Needs</p><p className="master-brand-caption">{current.id === "dashboard" ? <>{t("Stationery")} · {t("Xerox")}<br />{t("Gifts")} · {t("Milk & Dairy")}</> : t("Business Management")}</p></div>
    </div>
  );

  return (
    <AdminLanguageContext.Provider value={language}><div lang={language} className={cn("admin-shell min-h-svh bg-[#F8FAFC] font-['Inter_Variable',sans-serif] text-[#111827]", darkMode && "admin-shell-dark", current.id === "dashboard" && "master-shell")}>
      <aside className={cn("admin-sidebar fixed inset-y-0 left-0 z-30 hidden flex-col overflow-y-auto border-r border-white/10 bg-[#0B192B] transition-[width] lg:flex", sidebarCollapsed ? "w-[84px]" : "w-[210px]")}>
        {sidebarCollapsed ? <div className="flex justify-center py-5"><img src="/brand/harm-daily-needs-mark.svg" alt="H.A.R.M" className="size-11" /></div> : brand}
        <SidebarNav active={current.id} collapsed={sidebarCollapsed} onPick={pick} />
        <div className="mt-auto space-y-1 border-t border-white/10 p-3">
          {current.id === "dashboard" && !sidebarCollapsed ? <details className="compact-sidebar-account"><summary><Store /><span>Store: HARM<small>{t("Owner")}</small></span><i aria-hidden="true" /></summary><div><Link to="/" data-testid="admin-view-store-link"><Store />{t("View Store")}</Link><button type="button" onClick={() => endSession("/admin/login")} data-testid="admin-logout-button"><LogOut />{t("Logout")}</button></div></details> : <>
          <Link to="/" title={sidebarCollapsed ? "View Store" : undefined} className={cn("flex items-center gap-3 rounded-xl py-2.5 text-[15px] font-semibold text-slate-200 hover:bg-white/10", sidebarCollapsed ? "justify-center px-2" : "px-3.5")} data-testid="admin-view-store-link"><Store className="size-5" />{sidebarCollapsed ? null : t("View Store")}</Link>
          <button type="button" title={sidebarCollapsed ? "Logout" : undefined} onClick={() => endSession("/admin/login")} className={cn("flex w-full items-center gap-3 rounded-xl py-2.5 text-[15px] font-semibold text-red-300 hover:bg-red-950/50", sidebarCollapsed ? "justify-center px-2" : "px-3.5")} data-testid="admin-logout-button"><LogOut className="size-5" />{sidebarCollapsed ? null : t("Logout")}</button>
          </>}
        </div>
      </aside>

      <Sheet open={mobileNav} onOpenChange={setMobileNav}>
        <SheetContent side="left" className="admin-mobile-sidebar w-[280px] overflow-y-auto bg-[#0B192B] p-0">
          <SheetTitle className="sr-only">Admin navigation</SheetTitle>
          {brand}
          <SidebarNav active={current.id} onPick={pick} />
          <button type="button" onClick={() => endSession("/admin/login")} className="m-3 flex items-center gap-3 rounded-xl px-3.5 py-2.5 font-semibold text-red-600" data-testid="admin-mobile-logout-button"><LogOut className="size-5" /> Logout</button>
        </SheetContent>
      </Sheet>

      <div className={cn("transition-[padding] lg:pl-[210px]", sidebarCollapsed && "lg:pl-[84px]")}>
        <header className={cn("sticky top-0 z-20 flex min-h-16 flex-wrap items-center gap-2 border-b border-slate-200 bg-white/95 px-3 py-3 backdrop-blur sm:px-4", current.id === "dashboard" && "admin-command-header")}>
          <button type="button" className="rounded-lg p-2 hover:bg-slate-100 lg:hidden" onClick={() => setMobileNav(true)} aria-label="Open menu" data-testid="admin-mobile-menu-button"><Menu className="size-5" /></button>
          <button type="button" className="hidden rounded-lg p-2 text-[#10243A] hover:bg-slate-100 lg:block" onClick={() => setSidebarCollapsed((value) => !value)} aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"} data-testid="admin-sidebar-toggle">{sidebarCollapsed ? <PanelLeftOpen className="size-5" /> : <PanelLeftClose className="size-5" />}</button>
          <current.icon className="size-6 shrink-0 text-[#D7B56D]" />
          <div className="admin-header-title min-w-0 flex-1"><div className="master-banner-copy">
            <h1 className="text-base font-extrabold leading-tight sm:text-xl" data-testid="admin-section-title">{t(current.id === "dashboard" ? "Business Dashboard" : current.label)}</h1>
            {current.id === "dashboard" ? <p className="admin-header-subtitle mt-1 text-xs">{["Stationery", "Xerox & Printing", "Gift Shop", "Milk & Dairy"].map(t).join(" · ")}</p> : null}
          </div></div>
          <div className={current.id === "dashboard" ? "dashboard-header-filters-slot" : "hidden"}><div id="dashboard-header-filters" /><div id="dashboard-header-notices" className="master-header-notices" /></div>
          <div className="admin-header-actions ml-auto flex w-full min-w-0 items-center gap-2 md:w-auto">
            {current.id === "dashboard" ? <button type="button" className="master-search-trigger" aria-label="Open search" onClick={() => { setSearchOpen(true); requestAnimationFrame(() => searchInput.current?.focus()); }}><Search className="size-5" /></button> : null}
            {current.id !== "dashboard" ? <AdminQuickAdd onNavigate={pick} /> : null}
            <form className={cn("admin-search-form relative min-w-0 flex-1 md:w-44 xl:w-52", current.id === "dashboard" && "master-search-form", searchOpen && "is-open")} onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setSearchOpen(false); }} onSubmit={(event) => { event.preventDefault(); setSearchOpen(false); const search = globalSearch.trim(); if (search) navigate("/admin/ledger", { state: { search } }); }}>
              <label className="admin-header-search flex h-9 w-full items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 text-slate-500">
                <Search className="size-4 shrink-0" />
                <input ref={searchInput} aria-label="Search products, invoices and customers" aria-keyshortcuts="Control+k Meta+k" value={globalSearch} onFocus={() => setSearchOpen(true)} onChange={(event) => { setGlobalSearch(event.target.value); setSearchOpen(true); }} onKeyDown={(event) => { if (event.key === "Escape") setSearchOpen(false); }} placeholder={t("Search products, invoices, customers…")} className="min-w-0 flex-1 bg-transparent text-xs text-slate-900 outline-none placeholder:text-slate-400" data-testid="admin-global-search" />
                <kbd className="admin-search-shortcut">Ctrl + K</kbd>
              </label>
              {searchOpen && globalSearch.trim() ? <div className="admin-search-destinations" aria-label="Search in">{[["Products", "products"], ["Invoices & transactions", "ledger"], ["Customers", "customers"]].map(([label, target]) => <button type="button" key={target} onClick={() => { setSearchOpen(false); navigate(`/admin/${target}`, { state: { search: globalSearch.trim() } }); }}>{t(`Search ${label}`)}</button>)}</div> : null}
            </form>
            <button type="button" onClick={() => pick("alerts")} aria-label={activeAlerts.isError ? "Notifications unavailable" : `Notifications, ${unreadAlerts} unread`} className="relative flex items-center rounded-full p-2" data-testid="header-alerts-button"><Bell className="size-5" />{unreadAlerts > 0 ? <span className="absolute -right-1 -top-1 rounded-full bg-red-500 px-1.5 text-[10px] font-bold text-white">{unreadAlerts}</span> : null}</button>
            <button type="button" onClick={() => setDarkMode((value) => { window.localStorage.setItem("harm-admin-dark-v4", String(!value)); return !value; })} className="rounded-lg border border-slate-200 p-2 text-[#10243A] hover:bg-slate-100" aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"} data-testid="admin-theme-toggle">{darkMode ? <Sun className="size-4" /> : <Moon className="size-4" />}</button>
            {current.id === "dashboard" ? <label className="admin-language"><span className="sr-only">Display language</span><select aria-label="Display language" value={language} onChange={(event) => { const next = event.target.value as AdminLanguage; setLanguage(next); window.localStorage.setItem("harm-admin-language", next); }}><option value="en" aria-label="English">EN</option><option value="te" aria-label="Telugu">TE</option><option value="hi" aria-label="Hindi">HI</option></select></label> : null}
            {current.id !== "dashboard" ? <button type="button" onClick={() => pick("pos")} className="hidden items-center gap-1.5 rounded-xl bg-[#D7B56D] px-3 py-2 text-sm font-bold text-[#10243A] hover:bg-[#E8D5A5] xl:flex" data-testid="header-new-bill-button"><ShoppingCart className="size-4" /> New Bill</button> : null}
            <details className="admin-owner-menu" onKeyDown={(event) => { if (event.key === "Escape") { event.currentTarget.open = false; event.currentTarget.querySelector("summary")?.focus(); } }}><summary aria-label="Owner account menu" data-testid="admin-email"><span className="admin-owner-avatar">{current.id === "dashboard" ? "H" : "OA"}</span><span className="admin-owner-label">{t(me.data?.role === "super_admin" ? "Owner Admin" : me.data?.role ?? "Admin")}</span><ChevronDown /></summary><div className="admin-owner-dropdown"><button type="button" onClick={(event) => { event.currentTarget.closest("details")!.open = false; pick("settings"); }}>{t("Account settings")}</button><Link to="/">{t("View store")}</Link><button type="button" onClick={() => endSession("/admin/login")}>{t("Log out")}</button></div></details>
          </div>
        </header>
        <main className={cn("admin-main p-3 sm:p-4 xl:p-5", current.id === "dashboard" && "master-main")}>{body}</main>
        <nav className="admin-bottom-nav" aria-label="Mobile primary navigation">
          {[{ id: "dashboard", label: "Home", icon: BarChart3 }, { id: "pos", label: "Billing", icon: Receipt }, { id: "inventory", label: "Stock", icon: Boxes }].map((item) => <button type="button" key={item.id} aria-current={current.id === item.id ? "page" : undefined} onClick={() => pick(item.id)}><item.icon /><span>{t(item.label)}</span></button>)}
          <button type="button" onClick={() => setMobileNav(true)} aria-label="More navigation"><Menu /><span>{t("More")}</span></button>
        </nav>
      </div>
    </div></AdminLanguageContext.Provider>
  );
}
