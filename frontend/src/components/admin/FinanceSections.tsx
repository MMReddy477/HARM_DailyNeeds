import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";
import { toast } from "sonner";
import {
  AlertTriangle, Check, ChevronLeft, ChevronRight, Download, FileSpreadsheet, RefreshCw,
  RotateCcw, Sparkles,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { downloadFile } from "@/components/admin/PosSection";
import type {
  DailyClose, ExpenseRecord, InventoryAlert, LedgerEntry, LedgerPage,
  Product, RecommendationReport,
} from "@/lib/types";
import { inr } from "@/lib/types";

type FinanceView = "expenses" | "ledger" | "closing" | "alerts" | "recommendations";

const todayInStore = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(new Date());
const reportMoney = (value: number | null | undefined) => value === null || value === undefined ? "Unavailable" : inr(value);
const panelClass = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm";
const fieldClass = "h-10 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900";

function errorText(error: unknown, fallback: string) {
  if (error instanceof ApiError) {
    const body = error.body as { detail?: unknown } | null;
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) return body.detail.map((item) => (item as { msg?: string }).msg ?? "Invalid input").join(", ");
  }
  return fallback;
}

function StatusMessage({ loading, error, empty }: { loading: boolean; error: boolean; empty?: string }) {
  if (loading) return <p className="py-6 text-center text-sm text-slate-500">Loading records…</p>;
  if (error) return <p role="alert" className="py-6 text-center text-sm text-red-700">Could not load these records. Refresh and try again.</p>;
  if (empty) return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>;
  return null;
}

export default function FinanceSections({ view }: { view: FinanceView }) {
  switch (view) {
    case "expenses": return <ExpensesSection />;
    case "ledger": return <LedgerSection />;
    case "closing": return <ClosingSection />;
    case "alerts": return <AlertsSection />;
    case "recommendations": return <RecommendationsSection />;
  }
}

function ExpensesSection() {
  const qc = useQueryClient();
  const categoriesQuery = useQuery({
    queryKey: ["products", "admin-all"],
    queryFn: () => apiGet<Product[]>("/products?limit=200"),
  });
  const expenseQuery = useQuery({
    queryKey: ["admin-expenses"],
    queryFn: () => apiGet<ExpenseRecord[]>("/admin/expenses"),
  });
  const categories = useMemo(
    () => [...new Set((categoriesQuery.data ?? []).map((p) => p.category).filter(Boolean))].sort(),
    [categoriesQuery.data],
  );
  const [amount, setAmount] = useState("");
  const [category, setCategory] = useState("");
  const [businessCategory, setBusinessCategory] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("cash");
  const [occurredOn, setOccurredOn] = useState(todayInStore);
  const [vendor, setVendor] = useState("");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [reversing, setReversing] = useState<ExpenseRecord | null>(null);
  const [reason, setReason] = useState("");
  const create = useMutation({
    mutationFn: () => apiPost<ExpenseRecord>("/admin/expenses", {
      amount: Number(amount), category: category.trim(), business_category: businessCategory,
      payment_method: paymentMethod, occurred_on: occurredOn, vendor: vendor.trim(),
      reference: reference.trim(), note: note.trim(),
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-expenses"] });
      qc.invalidateQueries({ queryKey: ["admin-dashboard-report"] });
      toast.success("Expense recorded");
      setAmount(""); setCategory(""); setBusinessCategory(""); setVendor(""); setReference(""); setNote("");
    },
    onError: (error) => toast.error(errorText(error, "Could not record this expense")),
  });
  const reverse = useMutation({
    mutationFn: () => apiPost<ExpenseRecord>(`/admin/expenses/${encodeURIComponent(reversing?.id ?? "")}/reverse`, { reason }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-expenses"] });
      qc.invalidateQueries({ queryKey: ["admin-dashboard-report"] });
      setReversing(null); setReason(""); toast.success("Expense reversal recorded in the audit trail");
    },
    onError: (error) => toast.error(errorText(error, "Could not reverse this expense")),
  });

  return (
    <div className="space-y-5">
      <section className={panelClass}>
        <div className="mb-4">
          <h2 className="text-lg font-bold text-[#10243A]">Record operating expense</h2>
          <p className="text-sm text-slate-500">Expenses are append-only. Correct a posted entry with a reasoned reversal.</p>
        </div>
        {categoriesQuery.isError ? <p role="alert" className="mb-3 text-sm text-red-700">Product business categories could not be loaded; expenses can still be recorded as store-wide.</p> : null}
        <form className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
          <label className="grid gap-1.5 text-sm font-medium">Amount (INR)<Input type="number" min="0.01" step="0.01" required value={amount} onChange={(e) => setAmount(e.target.value)} /></label>
          <label className="grid gap-1.5 text-sm font-medium">Expense category<Input required minLength={2} maxLength={80} value={category} onChange={(e) => setCategory(e.target.value)} placeholder="Rent, utilities…" /></label>
          <label className="grid gap-1.5 text-sm font-medium">Business category
            <select className={fieldClass} value={businessCategory} onChange={(e) => setBusinessCategory(e.target.value)}>
              <option value="">Store-wide / unallocated</option>
              {categories.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </label>
          <label className="grid gap-1.5 text-sm font-medium">Payment method<select className={fieldClass} value={paymentMethod} onChange={(e) => setPaymentMethod(e.target.value)}><option value="cash">Cash</option><option value="upi">UPI</option><option value="card">Card</option><option value="bank">Bank</option></select></label>
          <label className="grid gap-1.5 text-sm font-medium">Date<Input type="date" required value={occurredOn} max={todayInStore()} onChange={(e) => setOccurredOn(e.target.value)} /></label>
          <label className="grid gap-1.5 text-sm font-medium">Vendor / payee<Input maxLength={120} value={vendor} onChange={(e) => setVendor(e.target.value)} /></label>
          <label className="grid gap-1.5 text-sm font-medium">Reference<Input maxLength={120} value={reference} onChange={(e) => setReference(e.target.value)} /></label>
          <label className="grid gap-1.5 text-sm font-medium">Note<Input maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label>
          <div className="sm:col-span-2 xl:col-span-4"><Button type="submit" disabled={create.isPending || !amount || Number(amount) <= 0}>{create.isPending ? "Saving…" : "Record expense"}</Button></div>
        </form>
      </section>

      {reversing ? (
        <section className="rounded-2xl border border-amber-300 bg-amber-50 p-4">
          <form className="grid gap-3 sm:grid-cols-[1fr_auto_auto]" onSubmit={(event) => { event.preventDefault(); reverse.mutate(); }}>
            <label className="grid gap-1 text-sm font-semibold">Reversal reason for {inr(reversing.amount)}
              <Input required minLength={5} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Explain why this record is being corrected" />
            </label>
            <Button type="submit" className="self-end" disabled={reverse.isPending || reason.trim().length < 5}><RotateCcw className="size-4" />Confirm reversal</Button>
            <Button type="button" variant="outline" className="self-end" onClick={() => { setReversing(null); setReason(""); }}>Cancel</Button>
          </form>
        </section>
      ) : null}

      <section className={panelClass}>
        <h2 className="mb-3 text-lg font-bold text-[#10243A]">Expense register</h2>
        <StatusMessage loading={expenseQuery.isLoading} error={expenseQuery.isError} empty={!expenseQuery.isLoading && !expenseQuery.isError && !expenseQuery.data?.length ? "No expenses recorded yet." : undefined} />
        {expenseQuery.data?.length ? <Table>
          <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Category</TableHead><TableHead>Business</TableHead><TableHead>Payee / reference</TableHead><TableHead>Method</TableHead><TableHead>Amount</TableHead><TableHead>Status</TableHead><TableHead /></TableRow></TableHeader>
          <TableBody>{expenseQuery.data.map((item) => <TableRow key={item.id}>
            <TableCell>{item.occurred_on}</TableCell><TableCell className="font-semibold">{item.category}</TableCell><TableCell>{item.business_category || "Unallocated"}</TableCell>
            <TableCell>{item.vendor || "—"}{item.reference ? <span className="block text-xs text-slate-500">{item.reference}</span> : null}</TableCell><TableCell className="uppercase">{item.payment_method}</TableCell>
            <TableCell className={item.amount_paise < 0 ? "text-emerald-700" : "font-semibold"}>{inr(item.amount)}</TableCell><TableCell className="capitalize">{item.status.replace("_", " ")}</TableCell>
            <TableCell>{item.entry_type === "expense" && item.status === "posted" ? <Button type="button" size="sm" variant="outline" onClick={() => setReversing(item)}><RotateCcw className="size-3.5" />Reverse</Button> : null}</TableCell>
          </TableRow>)}</TableBody>
        </Table> : null}
      </section>
    </div>
  );
}

function LedgerSection() {
  const location = useLocation();
  const initialSearch = (location.state as { search?: unknown } | null)?.search;
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [transactionType, setTransactionType] = useState("");
  const [search, setSearch] = useState(typeof initialSearch === "string" ? initialSearch : "");
  const [page, setPage] = useState(1);
  const query = useMemo(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "50" });
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    if (transactionType) params.set("transaction_type", transactionType);
    if (search.trim()) params.set("q", search.trim());
    return params.toString();
  }, [page, startDate, endDate, transactionType, search]);
  const ledger = useQuery({
    queryKey: ["admin-ledger", query],
    queryFn: () => apiGet<LedgerPage>(`/admin/ledger?${query}`),
    enabled: !startDate || !endDate || startDate <= endDate,
  });
  const exportLedger = async (format: "csv" | "xlsx") => {
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    if (transactionType) params.set("transaction_type", transactionType);
    if (search.trim()) params.set("q", search.trim());
    try {
      await downloadFile(`/admin/ledger/export.${format}?${params}`, `harm-ledger-${todayInStore()}.${format}`);
      toast.success(`${format.toUpperCase()} ledger downloaded`);
    } catch { toast.error("Ledger export failed"); }
  };
  const totalPages = Math.max(1, Math.ceil((ledger.data?.total ?? 0) / 50));
  const entries = ledger.data?.items ?? [];
  return (
    <section className={panelClass}>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="mr-auto"><h2 className="text-lg font-bold text-[#10243A]">Central transaction ledger</h2><p className="text-sm text-slate-500">Financial entries are separated from non-financial stock movements.</p></div>
        <label className="grid gap-1 text-xs font-semibold">From<Input type="date" value={startDate} max={endDate || undefined} onChange={(e) => { setStartDate(e.target.value); setPage(1); }} /></label>
        <label className="grid gap-1 text-xs font-semibold">To<Input type="date" value={endDate} min={startDate || undefined} onChange={(e) => { setEndDate(e.target.value); setPage(1); }} /></label>
        <label className="grid gap-1 text-xs font-semibold">Transaction type<select className={fieldClass} value={transactionType} onChange={(e) => { setTransactionType(e.target.value); setPage(1); }}><option value="">All types</option><option value="retail_sale">POS bill</option><option value="sale">Manual product sale</option><option value="inventory_purchase">Inventory purchase</option><option value="operating_expense">Operating expense</option><option value="expense_reversal">Expense reversal</option><option value="xerox-bw">B&amp;W Xerox</option><option value="xerox-bw-2side">Two-sided Xerox</option><option value="xerox-color">Color Xerox</option><option value="print">Printout</option><option value="scan">Scanning</option><option value="lamination">Lamination</option><option value="binding">Spiral binding</option><option value="photo-print">Photo printing</option><option value="money-transfer">Money transfer</option></select></label>
        <label className="grid gap-1 text-xs font-semibold">Search<Input value={search} maxLength={120} onChange={(e) => { setSearch(e.target.value); setPage(1); }} placeholder="ID, reference, party…" /></label>
        <Button type="button" variant="outline" onClick={() => void exportLedger("csv")}><Download className="size-4" />CSV</Button>
        <Button type="button" variant="outline" onClick={() => void exportLedger("xlsx")}><FileSpreadsheet className="size-4" />Excel</Button>
      </div>
      {startDate && endDate && startDate > endDate ? <p role="alert" className="mb-3 text-sm text-red-700">Start date must be on or before end date.</p> : null}
      <StatusMessage loading={ledger.isLoading} error={ledger.isError} empty={!ledger.isLoading && !ledger.isError && !entries.length ? "No transactions match these filters." : undefined} />
      {entries.length ? <Table>
        <TableHeader><TableRow><TableHead>Date / ID</TableHead><TableHead>Type</TableHead><TableHead>Reference / detail</TableHead><TableHead>Customer / supplier</TableHead><TableHead>Method</TableHead><TableHead>Amount</TableHead><TableHead>Status</TableHead><TableHead>Class</TableHead></TableRow></TableHeader>
        <TableBody>{entries.map((item: LedgerEntry) => <TableRow key={`${item.source}:${item.id}`}>
          <TableCell>{item.occurred_on}<span className="block max-w-36 truncate text-xs text-slate-500" title={item.id}>{item.id}</span></TableCell>
          <TableCell className="capitalize">{item.transaction_type.replaceAll("_", " ")}</TableCell>
          <TableCell>{item.reference || "—"}<span className="block max-w-56 truncate text-xs text-slate-500">{item.description}</span></TableCell>
          <TableCell>{item.customer || item.supplier || "—"}</TableCell><TableCell className="uppercase">{item.payment_method}</TableCell>
          <TableCell className={`font-semibold ${item.amount < 0 ? "text-red-700" : "text-slate-900"}`}>{inr(item.amount)}</TableCell><TableCell className="capitalize">{item.status}</TableCell>
          <TableCell>{item.financial ? "Financial" : "Stock movement"}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : null}
      <div className="mt-4 flex items-center justify-between text-sm text-slate-600"><span>{ledger.data ? `${ledger.data.total} entries · page ${page} of ${totalPages}` : ""}</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}><ChevronLeft />Previous</Button><Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next<ChevronRight /></Button></div></div>
    </section>
  );
}

function ClosingSection() {
  const qc = useQueryClient();
  const [date, setDate] = useState(todayInStore);
  const [openingCash, setOpeningCash] = useState("");
  const [countedCash, setCountedCash] = useState("");
  const [approved, setApproved] = useState(false);
  const [reopenReason, setReopenReason] = useState("");
  const closing = useQuery({
    queryKey: ["admin-closing-preview", date, openingCash],
    queryFn: () => apiGet<DailyClose>(`/admin/closing?date=${encodeURIComponent(date)}${openingCash !== "" ? `&opening_cash=${encodeURIComponent(openingCash)}` : ""}`),
    enabled: Boolean(date) && (openingCash === "" || Number(openingCash) >= 0),
  });
  useEffect(() => {
    if (closing.data?.status === "closed" || closing.data?.status === "reopened") {
      setOpeningCash(closing.data.opening_cash === null ? "" : String(closing.data.opening_cash));
      setCountedCash(closing.data.actual_counted_cash === null ? "" : String(closing.data.actual_counted_cash));
    }
  }, [closing.data]);
  const history = useQuery({ queryKey: ["admin-closings"], queryFn: () => apiGet<DailyClose[]>("/admin/closings?limit=30") });
  const finalize = useMutation({
    mutationFn: () => apiPost<DailyClose>("/admin/closing", {
      date, opening_cash: Number(openingCash), actual_counted_cash: Number(countedCash), approval_confirmed: approved,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-closing-preview"] }); qc.invalidateQueries({ queryKey: ["admin-closings"] }); toast.success("Daily close finalized and approval recorded"); setApproved(false); },
    onError: (error) => toast.error(errorText(error, "Could not finalize daily close")),
  });
  const reopen = useMutation({
    mutationFn: () => apiPost<DailyClose>(`/admin/closing/${encodeURIComponent(date)}/reopen`, { reason: reopenReason }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-closing-preview"] }); qc.invalidateQueries({ queryKey: ["admin-closings"] }); toast.success("Business day reopened; audit entry recorded"); setReopenReason(""); },
    onError: (error) => toast.error(errorText(error, "Could not reopen this business day")),
  });
  const r = closing.data;
  return <div className="space-y-5">
    <section className={panelClass}>
      <div className="mb-4"><h2 className="text-lg font-bold text-[#10243A]">Daily business closing</h2><p className="text-sm text-slate-500">Owner approval is required. This is an operational estimate from currently recorded data.</p></div>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="grid gap-1.5 text-sm font-medium">Business date<Input type="date" max={todayInStore()} value={date} onChange={(e) => setDate(e.target.value)} /></label>
        <label className="grid gap-1.5 text-sm font-medium">Opening cash (INR)<Input type="number" min="0" step="0.01" value={openingCash} onChange={(e) => setOpeningCash(e.target.value)} /></label>
        <label className="grid gap-1.5 text-sm font-medium">Actual counted cash (INR)<Input type="number" min="0" step="0.01" value={countedCash} onChange={(e) => setCountedCash(e.target.value)} /></label>
      </div>
      <StatusMessage loading={closing.isLoading} error={closing.isError} />
      {r ? <>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ["Opening cash", reportMoney(r.opening_cash)], ["Cash sales", reportMoney(r.cash_sales)], ["Cash expenses", inr(r.cash_expenses)], ["Recorded cash stock purchases", inr(r.cash_purchases ?? 0)],
            ["Expected cash", reportMoney(r.expected_closing_cash)], ["Cash difference", countedCash && r.expected_closing_cash !== null && r.expected_cash_available ? inr(Number(countedCash) - r.expected_closing_cash) : "Unavailable"],
            ["Total sales", inr(r.total_sales)], ["Gross profit · estimate", reportMoney(r.gross_profit)],
            ["Operating expenses", inr(r.operating_expenses)], ["Net operating profit · estimate", reportMoney(r.net_operating_profit)],
          ].map(([label, value]) => <div key={label} className="rounded-xl bg-slate-50 p-4"><p className="text-xs font-semibold uppercase text-slate-500">{label}</p><p className="mt-1 text-xl font-extrabold text-[#10243A]">{value}</p></div>)}
        </div>
        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4"><p className="font-semibold text-amber-900">Known closing limitations</p><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-900">{r.limitations.map((item) => <li key={item}>{item}</li>)}</ul></div>
        {r.status === "closed" ? <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4"><p className="font-bold text-emerald-900">Closed by {r.approved_by || "authorized owner"} · {r.approved_at ? new Date(r.approved_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "time unavailable"}</p><p className="mt-1 text-sm text-emerald-900">Counted cash {reportMoney(r.actual_counted_cash)} · variance {reportMoney(r.cash_difference)}</p><div className="mt-3 flex flex-wrap gap-2"><Input className="max-w-md bg-white" minLength={8} maxLength={500} value={reopenReason} onChange={(e) => setReopenReason(e.target.value)} placeholder="Reason required to reopen this closed day" /><Button variant="outline" disabled={reopen.isPending || reopenReason.trim().length < 8} onClick={() => reopen.mutate()}><RotateCcw />Reopen with reason</Button></div></div> : <form className="mt-4 flex flex-wrap items-center gap-3" onSubmit={(e) => { e.preventDefault(); finalize.mutate(); }}>
          <label className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={approved} onChange={(e) => setApproved(e.target.checked)} />I approve finalizing this business day</label>
          <Button type="submit" disabled={!approved || !openingCash || Number(openingCash) < 0 || !countedCash || Number(countedCash) < 0 || !r.expected_cash_available || r.expected_closing_cash === null || finalize.isPending}>{finalize.isPending ? "Finalizing…" : "Finalize daily close"}</Button>
          {!r.expected_cash_available ? <p role="status" className="text-sm text-amber-800">Record opening cash and all payment methods before finalizing a cash variance.</p> : null}
        </form>}
        {r.audit_history.length ? <div className="mt-4"><h3 className="font-bold">Audit history</h3><ul className="mt-2 space-y-2 text-sm">{r.audit_history.map((event, index) => <li key={String(event.event_id ?? index)} className="rounded-lg border p-3">{String(event.action ?? "event")} · {String(event.performed_by ?? "unknown")} · {String(event.performed_at ?? "")}{event.reason ? ` · ${String(event.reason)}` : ""}</li>)}</ul></div> : null}
      </> : null}
    </section>
    <section className={panelClass}><h2 className="mb-3 text-lg font-bold text-[#10243A]">Recent finalized business days</h2>
      <StatusMessage loading={history.isLoading} error={history.isError} empty={!history.isLoading && !history.isError && !history.data?.length ? "No finalized closings yet." : undefined} />
      {history.data?.length ? (
        <Table>
          <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Status</TableHead><TableHead>Expected cash</TableHead><TableHead>Counted cash</TableHead><TableHead>Variance</TableHead><TableHead>Approved by</TableHead></TableRow></TableHeader>
          <TableBody>{history.data.map((item) => (
            <TableRow key={item.date} className="cursor-pointer" onClick={() => setDate(item.date)}>
              <TableCell>{item.date}</TableCell>
              <TableCell className="capitalize">{item.status}</TableCell>
              <TableCell>{item.expected_cash_available === true ? reportMoney(item.expected_closing_cash) : "Unavailable"}</TableCell>
              <TableCell>{reportMoney(item.actual_counted_cash)}</TableCell>
              <TableCell>{item.expected_cash_available === true ? reportMoney(item.cash_difference) : "Unavailable"}</TableCell>
              <TableCell>{item.approved_by || "—"}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      ) : null}
    </section>
  </div>;
}

function AlertsSection() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<"active" | "resolved" | "all">("active");
  const alerts = useQuery({ queryKey: ["admin-alerts", status], queryFn: () => apiGet<InventoryAlert[]>(`/admin/alerts?status=${status}`), refetchInterval: 60_000 });
  const refresh = useMutation({
    mutationFn: () => apiPost<{ active: number; resolved: number }>("/admin/alerts/reconcile", {}),
    onSuccess: (result) => { qc.invalidateQueries({ queryKey: ["admin-alerts"] }); qc.invalidateQueries({ queryKey: ["admin-summary"] }); toast.success(`Alerts refreshed · ${result.active} active, ${result.resolved} resolved`); },
    onError: (error) => toast.error(errorText(error, "Could not refresh inventory alerts")),
  });
  const acknowledge = useMutation({
    mutationFn: (id: string) => apiPost<InventoryAlert>(`/admin/alerts/${encodeURIComponent(id)}/acknowledge`, {}),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-alerts"] }); toast.success("Alert acknowledged"); },
    onError: (error) => toast.error(errorText(error, "Could not acknowledge this alert")),
  });
  return <section className={panelClass}>
    <div className="mb-4 flex flex-wrap items-center gap-3"><div className="mr-auto"><h2 className="text-lg font-bold text-[#10243A]">Inventory notification center</h2><p className="text-sm text-slate-500">Unresolved conditions are deduplicated and can be acknowledged by the owner.</p></div>
      <select aria-label="Alert status" className={fieldClass} value={status} onChange={(e) => setStatus(e.target.value as typeof status)}><option value="active">Active</option><option value="resolved">Resolved</option><option value="all">All alerts</option></select>
      <Button variant="outline" disabled={refresh.isPending} onClick={() => refresh.mutate()}><RefreshCw className={`size-4 ${refresh.isPending ? "animate-spin" : ""}`} />Refresh conditions</Button>
    </div>
    <StatusMessage loading={alerts.isLoading} error={alerts.isError} empty={!alerts.isLoading && !alerts.isError && !alerts.data?.length ? "No alerts in this view." : undefined} />
    <div className="space-y-3">{alerts.data?.map((item) => <article key={item.id} className={`rounded-xl border p-4 ${item.severity === "critical" ? "border-red-300 bg-red-50" : item.severity === "warning" ? "border-amber-300 bg-amber-50" : "border-sky-200 bg-sky-50"}`}>
      <div className="flex flex-wrap items-start gap-3"><AlertTriangle className="mt-0.5 size-5 shrink-0" /><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h3 className="font-bold">{item.title}</h3><span className="rounded-full bg-white/70 px-2 py-0.5 text-xs font-bold uppercase">{item.severity}</span><span className="text-xs capitalize">{item.status}{item.acknowledged ? " · acknowledged" : ""}</span></div><p className="mt-1 text-sm">{item.product_name} · {item.detail}</p><p className="mt-1 text-xs text-slate-600">Updated {new Date(item.updated_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })}</p></div>
        {item.status === "active" && !item.acknowledged ? <Button variant="outline" size="sm" disabled={acknowledge.isPending} onClick={() => acknowledge.mutate(item.id)}><Check className="size-4" />Acknowledge</Button> : null}
      </div>
    </article>)}</div>
  </section>;
}

function RecommendationsSection() {
  const recommendations = useQuery({
    queryKey: ["admin-recommendations"],
    queryFn: () => apiGet<RecommendationReport>("/admin/recommendations"),
    refetchInterval: 5 * 60_000,
  });
  return <section className={panelClass}>
    <div className="mb-4"><h2 className="flex items-center gap-2 text-lg font-bold text-[#10243A]"><Sparkles className="size-5 text-amber-600" />Business recommendations</h2><p className="text-sm text-slate-500">Rule-based guidance from recorded HARM data. No financial action is executed automatically.</p></div>
    <StatusMessage loading={recommendations.isLoading} error={recommendations.isError} empty={!recommendations.isLoading && !recommendations.isError && !recommendations.data?.items.length ? "No actionable recommendations from the currently available records." : undefined} />
    <div className="grid gap-3 lg:grid-cols-2">{recommendations.data?.items.map((item) => <article key={item.id} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
      <div className="flex items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-amber-700">{item.kind.replaceAll("_", " ")} · {item.confidence}</p><h3 className="mt-1 font-bold text-[#10243A]">{item.title}</h3></div>{item.estimated_impact !== null ? <span className="shrink-0 rounded-lg bg-white px-3 py-2 text-sm font-bold">{inr(item.estimated_impact)}<small className="ml-1 font-medium text-slate-500">estimated</small></span> : null}</div>
      <p className="mt-2 text-sm text-slate-700">{item.reason}</p><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">{item.evidence.map((evidence) => <li key={evidence}>{evidence}</li>)}</ul>
      <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-semibold text-amber-950">Suggested action: {item.suggested_action}<span className="mt-1 block text-xs font-normal">{item.impact_note}</span></p>
    </article>)}</div>
    {recommendations.data?.limitations.length ? <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4"><h3 className="font-bold text-amber-950">Data limitations</h3><ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-900">{recommendations.data.limitations.map((item) => <li key={item}>{item}</li>)}</ul></div> : null}
    {recommendations.data ? <p className="mt-4 text-xs text-slate-500">Generated {new Date(recommendations.data.generated_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" })} · period {recommendations.data.period_start} to {recommendations.data.period_end}</p> : null}
  </section>;
}
