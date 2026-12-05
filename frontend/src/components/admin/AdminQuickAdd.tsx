import { ChevronDown, Plus } from "lucide-react";

const ACTIONS = [
  ["New Bill", "pos"],
  ["Add Product", "products"],
  ["Add Purchase", "purchases"],
  ["Add Expense", "expenses"],
  ["Close Day", "closing"],
  ["Record Milk Payment", "milk-subs"],
  ["Print Orders", "xerox"],
] as const;

export default function AdminQuickAdd({ onNavigate }: { onNavigate: (section: string) => void }) {
  return (
    <details className="admin-quick-add relative shrink-0" onKeyDown={(event) => {
      if (event.key === "Escape") {
        event.currentTarget.open = false;
        event.currentTarget.querySelector("summary")?.focus();
      }
    }}>
      <summary className="flex min-h-9 cursor-pointer list-none items-center justify-center gap-2 rounded-xl border border-[#D7B56D] bg-gradient-to-b from-[#FFE291] to-[#EFB73E] px-4 py-2 text-sm font-bold text-[#142938] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#D7B56D]" data-testid="admin-quick-add">
        <Plus className="size-4" /> Quick Add <ChevronDown className="size-3.5" />
      </summary>
      <div className="admin-quick-add-menu absolute right-0 top-full z-30 mt-2 grid min-w-48 gap-1 rounded-xl border border-slate-200 bg-white p-2 text-sm shadow-xl">
        {ACTIONS.map(([label, target]) => (
          <button key={target} type="button" onClick={(event) => {
            event.currentTarget.closest("details")?.removeAttribute("open");
            onNavigate(target);
          }} className="rounded-lg px-3 py-2 text-left font-semibold text-[#10243A] hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#9A742A]">
            {label}
          </button>
        ))}
      </div>
    </details>
  );
}
