import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Trash2 } from "lucide-react";

import { useAdminTranslation } from "@/lib/adminI18n";
import { useSettings } from "./PosSection";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, apiDelete, apiGet, apiPost, apiPut } from "@/lib/api";
import { type Review, type StoreSettings } from "@/lib/types";

export { default as ReportsSection } from "./ReportsAnalytics";

export function SettingsSection() {
  const { t } = useAdminTranslation();
  const [dataScope, setDataScope] = useState(() => window.localStorage.getItem("harm-admin-data-scope-v2") ?? "business");
  const { data } = useSettings();
  const qc = useQueryClient();
  const [form, setForm] = useState<StoreSettings | null>(null);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const f = form ?? data;
  const save = useMutation({ mutationFn: () => apiPut<StoreSettings>("/settings", f), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-settings"] }); setForm(null); toast.success("Settings saved"); }, onError: () => toast.error("Check the email address and try again") });
  const changePassword = useMutation({
    mutationFn: () => apiPost<{ message: string }>("/auth/password", {
      current_password: currentPassword,
      new_password: newPassword,
    }),
    onSuccess: () => {
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPasswordError("");
      toast.success("Admin password updated");
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 401) {
        setPasswordError("Current password is incorrect");
        return;
      }
      if (error instanceof ApiError && error.status === 422) {
        setPasswordError("New password must be at least 12 characters");
        return;
      }
      setPasswordError("Could not update the password. Please try again.");
    },
  });
  if (!f) return <p className="text-slate-500">Loading…</p>;
  const field = (key: keyof StoreSettings, label: string, type = "text") => (
    <div className="space-y-1.5">
      <Label className="text-sm font-semibold">{label}</Label>
      <Input type={type} value={String(f[key] ?? "")} onChange={(e) => setForm({ ...f, [key]: type === "number" ? Number(e.target.value) : e.target.value })} className="h-11 text-base" data-testid={`settings-${key}-input`} />
    </div>
  );
  return (
    <div className="max-w-3xl space-y-5" data-testid="admin-settings-section">
      <section className="rounded-2xl border border-slate-200 bg-white p-5" data-testid="dashboard-display-settings"><h2 className="text-lg font-bold">{t("Dashboard display")}</h2><label className="mt-4 grid max-w-xs gap-2 text-sm font-semibold">{t("Financial records")}<select aria-label="Dashboard data" data-testid="dashboard-data-scope" className="h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm" value={dataScope} onChange={(event) => { setDataScope(event.target.value); window.localStorage.setItem("harm-admin-data-scope-v2", event.target.value); }}><option value="business">{t("Business only")}</option><option value="demo">{t("Demo only")}</option><option value="all">{t("All records")}</option></select></label><p className="mt-2 text-xs text-slate-500">{t("Saved for this browser")}</p><details className="mt-4 text-sm leading-relaxed" data-testid="dashboard-data-health"><summary className="cursor-pointer font-semibold">{t("Data & notes")}</summary><p className="mt-3">{t("Sales exclude GST. Profit uses recorded historical costs and posted operating expenses. Missing costs and unallocated category expenses show unavailable profit. Payments include recorded invoice GST and are separate from profit.")}</p><p className="mt-3">{t("Inventory and alerts are current. Balances, refunds, milk wastage and split-payment records are incomplete. Cash in hand is the latest counted cash for today.")}</p></details></section>

      <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-6">
        <h2 className="text-lg font-bold text-[#111827]">Store Settings</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {field("business_name", "Business Name")}
          {field("phone", "Phone Number")}
          <div className="sm:col-span-2">{field("address", "Business Address")}</div>
          {field("store_hours", "Store Hours")}
          {field("tax_percent", "Tax / GST % on bills", "number")}
          {field("daily_sales_target", "Daily sales target (INR, excluding GST)", "number")}
          {field("weekly_sales_target", "Weekly sales target (INR, excluding GST)", "number")}
          {field("monthly_sales_target", "Monthly sales target (INR, excluding GST)", "number")}
          <div className="sm:col-span-2">{field("google_review_link", "Google Review Link")}</div>
          <div className="sm:col-span-2">{field("report_email", "Report Email (11 PM closing + 7 AM dairy reorder list)", "email")}</div>
        </div>
        <p className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">Automatic WhatsApp (Twilio): <b className={f.whatsapp_auto ? "text-emerald-700" : "text-orange-600"}>{f.whatsapp_auto ? "Connected" : "Not connected — one-tap WhatsApp is used"}</b></p>
        <Button className="h-11 bg-[#6D28D9] px-6 text-base hover:bg-[#5B21B6]" disabled={!form || save.isPending} onClick={() => save.mutate()} data-testid="settings-save-button">Save Settings</Button>
      </div>

      <form
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6"
        data-testid="admin-password-section"
        onSubmit={(event) => {
          event.preventDefault();
          setPasswordError("");
          if (newPassword !== confirmPassword) {
            setPasswordError("New passwords do not match");
            return;
          }
          changePassword.mutate();
        }}
      >
        <div>
          <h2 className="text-lg font-bold text-[#111827]">Change Admin Password</h2>
          <p className="mt-1 text-sm text-slate-600">Choose a new password with at least 12 characters.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="admin-current-password">Current Password</Label>
            <Input id="admin-current-password" type="password" autoComplete="current-password" required maxLength={128} value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} data-testid="admin-current-password-input" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="admin-new-password">New Password</Label>
            <Input id="admin-new-password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} data-testid="admin-new-password-input" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="admin-confirm-password">Confirm New Password</Label>
            <Input id="admin-confirm-password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} data-testid="admin-confirm-password-input" />
          </div>
        </div>
        {passwordError ? <p className="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-700" role="alert" data-testid="admin-password-error">{passwordError}</p> : null}
        <Button type="submit" className="h-11 bg-[#6D28D9] px-6 text-base hover:bg-[#5B21B6]" disabled={!currentPassword || newPassword.length < 12 || !confirmPassword || changePassword.isPending} data-testid="admin-change-password-button">
          {changePassword.isPending ? "Updating…" : "Update Password"}
        </Button>
      </form>
    </div>
  );
}

export function ReviewsSection() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["reviews"], queryFn: () => apiGet<Review[]>("/reviews") });
  const remove = useMutation({ mutationFn: (id: string) => apiDelete<void>(`/reviews/${id}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["reviews"] }); toast.success("Review removed"); } });
  return (
    <div className="grid gap-3 md:grid-cols-2" data-testid="admin-reviews-section">
      {(data ?? []).map((r) => (
        <div key={r.id} className="flex gap-3 rounded-2xl border border-slate-200 bg-white p-4" data-testid={`admin-review-${r.id}`}>
          <div className="flex-1"><p className="font-bold">{r.name} <span className="text-amber-500">{"★".repeat(r.rating)}</span></p><p className="mt-1 text-[15px] text-slate-600">{r.comment}</p><p className="mt-1 text-xs text-slate-400">{new Date(r.created_at).toLocaleDateString("en-IN")}</p></div>
          <Button size="icon-sm" variant="ghost" className="text-red-600" aria-label="Delete review" onClick={() => window.confirm("Remove this review?") && remove.mutate(r.id)} data-testid={`admin-review-delete-${r.id}`}><Trash2 className="size-4" /></Button>
        </div>
      ))}
    </div>
  );
}
