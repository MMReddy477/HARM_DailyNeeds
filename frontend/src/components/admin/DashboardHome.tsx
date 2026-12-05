import { useQuery } from "@tanstack/react-query";
import { Wallet } from "lucide-react";
import { apiGet } from "@/lib/api";
import type { Overview } from "@/lib/types";
import { cn } from "@/lib/utils";

export { default } from "./BusinessOverview";

export const useOverview = () => useQuery({ queryKey: ["admin-summary", "overview"], queryFn: () => apiGet<Overview>("/admin/overview"), refetchInterval: 30_000 });

export function Kpi({ label, value, icon: Icon, tone, testid, hint, onClick, title }: { label: string; value: string; icon: typeof Wallet; tone: string; testid: string; hint?: string; onClick?: () => void; title?: string }) {
  const content = <div className="flex items-center gap-3"><span className={cn("flex size-10 shrink-0 items-center justify-center rounded-xl", tone)}><Icon className="size-5" /></span><div className="min-w-0"><p className="text-sm font-semibold text-slate-600">{label}</p><p className="mt-1 text-2xl font-extrabold tracking-tight text-[#111827]">{value}</p>{hint ? <p className="mt-1 text-xs font-medium text-slate-500">{hint}</p> : null}</div></div>;
  const className = "w-full rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm sm:p-5";
  return onClick ? <button type="button" className={className} onClick={onClick} title={title} data-testid={testid}>{content}</button> : <div className={className} data-testid={testid}>{content}</div>;
}
