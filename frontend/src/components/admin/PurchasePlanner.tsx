import { useState } from "react";
import { ShoppingCart } from "lucide-react";

import { useAllProducts } from "@/components/admin/CatalogSections";
import { purchasePlan, type PurchaseDraft } from "@/lib/dashboard";
import { inr } from "@/lib/types";

export default function PurchasePlanner({ onReview, onInventory }: { onReview: (draft: PurchaseDraft) => void; onInventory: () => void }) {
  const products = useAllProducts();
  const rows = purchasePlan(products.data ?? []);
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [budget, setBudget] = useState("");
  const quantityFor = (id: string, suggested: number) => {
    const value = quantities[id] ?? String(suggested);
    const parsed = value.trim() === "" ? NaN : Number(value);
    return Number.isSafeInteger(parsed) && parsed >= 0 ? parsed : null;
  };
  let knownCost = 0;
  let missingCosts = 0;
  let invalidQuantities = 0;
  for (const item of rows) {
    const quantity = quantityFor(item.productId, item.suggestedQuantity);
    if (quantity == null) invalidQuantities += 1;
    else if (quantity > 0 && item.unitCost == null) missingCosts += 1;
    else knownCost += Math.round(quantity * (item.unitCost ?? 0) * 100) / 100;
  }
  const complete = missingCosts === 0 && invalidQuantities === 0;
  const budgetValue = budget.trim() === "" ? null : Number(budget);
  const validBudget = budgetValue != null && Number.isFinite(budgetValue) && budgetValue >= 0;
  return (
    <section className="command-panel purchase-planner" data-testid="dashboard-purchase-planner">
      <div className="command-panel-title"><h2><ShoppingCart className="gold-icon" />Purchase Planner</h2><button type="button" onClick={onInventory}>Review inventory</button></div>
      {products.isPending ? <div className="dashboard-skeleton" aria-label="Loading stock levels"><span /><span /></div> : products.isError ? <div role="alert" className="dashboard-state"><p>Purchase suggestions could not be loaded.</p><button type="button" onClick={() => void products.refetch()}>Retry</button></div> : !rows.length ? <p className="command-empty">No active products in the loaded catalog need restocking.</p> : <>
        <p className="table-scroll-hint" id="purchase-planner-scroll-hint">Scroll sideways for costs and purchase review.</p>
        <div className="business-table-wrap" role="region" aria-label="Purchase suggestions table" aria-describedby="purchase-planner-scroll-hint" tabIndex={0}>
          <table className="purchase-plan-table"><thead><tr><th scope="col">Product</th><th scope="col">Stock</th><th scope="col">Min.</th><th scope="col">Order Qty</th><th scope="col">Est. Cost</th><th scope="col"><span className="sr-only">Action</span></th></tr></thead><tbody>
            {rows.map((item) => {
              const quantity = quantityFor(item.productId, item.suggestedQuantity);
              return <tr key={item.productId} data-testid={`purchase-plan-${item.productId}`}><th scope="row">{item.name}</th><td data-label="Stock">{item.stock}</td><td data-label="Minimum">{item.minimum}</td><td data-label="Order quantity"><input type="number" min={0} step={1} aria-label={`Order quantity for ${item.name}`} aria-invalid={quantity == null} value={quantities[item.productId] ?? item.suggestedQuantity} onChange={(event) => setQuantities((previous) => ({ ...previous, [item.productId]: event.target.value }))} /></td><td data-label="Estimated cost">{quantity == null ? "Invalid qty" : quantity === 0 ? inr(0) : item.unitCost == null ? "Unavailable" : inr(Math.round(quantity * item.unitCost * 100) / 100)}</td><td className="purchase-plan-action"><button type="button" disabled={quantity == null || quantity === 0} onClick={() => quantity != null && quantity > 0 && onReview({ productId: item.productId, quantity, costTotal: item.unitCost == null ? undefined : Math.round(quantity * item.unitCost * 100) / 100 })}>Review</button></td></tr>;
            })}
          </tbody></table>
        </div>
        <div className="purchase-plan-budget"><div><span>{complete ? "Estimated purchase budget" : "Known-cost subtotal"}</span><strong data-testid="purchase-plan-total">{inr(Math.round(knownCost * 100) / 100)}</strong></div><label>Budget limit (optional)<input aria-label="Purchase budget limit" type="number" min={0} step="0.01" value={budget} onChange={(event) => setBudget(event.target.value)} placeholder="Enter amount" /></label></div>
        {!complete ? <p className="performance-note" role="status">Estimate incomplete: {missingCosts} item(s) need buying costs; {invalidQuantities} quantity field(s) need correction.</p> : null}
        {budget !== "" ? <p className="purchase-budget-status" role="status" data-testid="purchase-budget-status">{!validBudget ? "Enter a valid non-negative budget." : !complete ? "Budget check unavailable until quantities and buying costs are complete." : knownCost > budgetValue! ? `${inr(Math.round((knownCost - budgetValue!) * 100) / 100)} over budget` : `${inr(Math.round((budgetValue! - knownCost) * 100) / 100)} remaining in budget`}</p> : null}
      </>}
      <details className="planner-explanation"><summary>How suggestions are calculated</summary><p>Suggestions restore maximum stock, or one unit above the reorder/safety minimum when no maximum is set. Costs use current buying prices; pending orders are not deducted. Review each purchase before saving.</p></details>
      {(products.data?.length ?? 0) >= 200 ? <p className="performance-note">Catalog limit reached: products beyond the first 200 are not included in this plan.</p> : null}
    </section>
  );
}
