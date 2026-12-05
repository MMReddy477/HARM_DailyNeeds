import { Target } from "lucide-react";
import { useAdminTranslation } from "@/lib/adminI18n";
import { inr } from "@/lib/types";

export function SalesTargetProgress({ compact = false, label, sales, target, loading, failed, onManage, onRetry }: { compact?: boolean; label: string; sales?: number; target?: number; loading: boolean; failed: boolean; onManage: () => void; onRetry: () => void }) {
  const { t } = useAdminTranslation();
  const targetKnown = !loading && !failed && target != null && Number.isFinite(target) && target >= 0;
  const salesKnown = !loading && !failed && sales != null && Number.isFinite(sales);
  const percent = salesKnown && targetKnown && target > 0 ? sales / target * 100 : null;
  const progress = percent == null ? 0 : Math.min(100, Math.max(0, percent));
  const remaining = salesKnown && targetKnown && target > 0 ? target - sales : null;
  const circumference = 2 * Math.PI * 103;
  return <section className={`step-two-target${compact ? " master-target-panel" : ""}`} data-testid="dashboard-sales-target-progress">
    <div className="step-two-target-heading"><div><Target aria-hidden="true" /><h2>{t("Sales Target Progress")}</h2><p>{t(label)}</p></div><button type="button" onClick={onManage}>{t("Edit target")}</button></div>
    {failed ? <div className="dashboard-state" role="alert"><p>Sales target data could not be loaded.</p><button type="button" onClick={onRetry}>{t("Retry")}</button></div> : <div className="step-two-target-body">
      <div className="step-two-ring" role={percent == null ? undefined : "progressbar"} aria-label={`${label} sales target`} aria-valuemin={percent == null ? undefined : 0} aria-valuemax={percent == null ? undefined : 100} aria-valuenow={percent == null ? undefined : progress} aria-valuetext={percent == null ? undefined : `${percent.toFixed(1)}% of target`}>
        <svg viewBox="0 0 240 240" aria-hidden="true"><circle className="step-two-ring-track" cx="120" cy="120" r="103" />{progress > 0 ? <circle className="step-two-ring-progress" cx="120" cy="120" r="103" transform="rotate(-90 120 120)" strokeDasharray={`${progress / 100 * circumference} ${circumference}`} /> : null}</svg>
        <div className="step-two-ring-text"><strong>{loading ? "…" : percent == null ? targetKnown && target === 0 ? "Not set" : "—" : `${percent.toFixed(1)}%`}</strong><span>{t("of target")}</span></div>
      </div>
      <dl className="step-two-target-values"><div><dt>{t("Sales target")}</dt><dd>{loading ? "Loading…" : !targetKnown ? t("Unavailable") : target > 0 ? inr(target) : <button type="button" onClick={onManage}>{t("Set target")}</button>}</dd></div><div><dt>{t("Achieved sales")}</dt><dd className="target-achieved">{loading ? "Loading…" : salesKnown ? inr(sales) : "Unavailable"}</dd></div><div><dt>{remaining != null && remaining < 0 ? t("Above target") : t("Remaining target")}</dt><dd className="target-remaining">{loading ? "Loading…" : remaining == null ? t("Unavailable") : inr(Math.abs(remaining))}</dd></div></dl>
    </div>}
    <p className="step-two-target-scope">{t("Store-wide sales excluding GST")}</p>
  </section>;
}
