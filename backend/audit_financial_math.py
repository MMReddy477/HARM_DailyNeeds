"""Read-only reconciliation of saved invoices and dashboard aggregates."""
import asyncio
import json
import logging
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from lib.db import db, verify_connection
from lib.money import decimal, invoice_totals, money
from lib.collections import is_customer_receipt
from routers.admin_ops import dashboard_report


async def main():
    await verify_connection()
    names = ("bills", "transactions", "expenses", "products")
    rows = dict(zip(names, await asyncio.gather(*(getattr(db, name).find({}).to_list(None) for name in names))))
    mismatches, checks, incomplete = [], 0, 0

    def compare(label, actual, expected):
        nonlocal checks
        checks += 1
        equal = actual is None and expected is None or actual is not None and expected is not None and decimal(actual).quantize(Decimal(".01")) == decimal(expected).quantize(Decimal(".01"))
        if not equal:
            mismatches.append({"check": label, "actual": actual, "expected": expected})

    by_bill = defaultdict(list)
    for row in rows["transactions"]:
        if row.get("bill_id") and not is_customer_receipt(row):
            by_bill[str(row["bill_id"])].append(row)
    for bill in rows["bills"]:
        reference = str(bill.get("id", ""))
        compare(f"invoice {reference}: total", bill.get("total"), money(decimal(bill.get("subtotal")) + decimal(bill.get("tax"))))
        items = bill.get("items") or []
        if items:
            computed = invoice_totals([SimpleNamespace(price=item.get("price", 0), cost=item.get("cost", 0), qty=item.get("qty", 1)) for item in items], 0)
            compare(f"invoice {reference}: line subtotal", bill.get("subtotal"), computed["subtotal"])
            compare(f"invoice {reference}: historical gross profit", bill.get("profit"), computed["profit"])
        else:
            incomplete += 1
        if reference in by_bill:
            compare(f"invoice {reference}: ledger sales", sum(decimal(row.get("amount")) for row in by_bill[reference]), bill.get("subtotal"))
        else:
            incomplete += 1

    summaries = []
    for scope in ("business", "demo", "all"):
        for period in ("this_month", "this_year"):
            report = await dashboard_report(period=period, demo_only=scope == "demo", exclude_demo=scope == "business", owner={"id": "read-only-audit"})
            matches = lambda row: scope == "all" or bool(row.get("is_demo")) == (scope == "demo")
            sales = [row for row in rows["transactions"] if matches(row) and not is_customer_receipt(row) and report.start_date <= str(row.get("recorded_date", "")) <= report.end_date]
            expenses = [row for row in rows["expenses"] if matches(row) and report.start_date <= str(row.get("occurred_on", "")) <= report.end_date and row.get("status", "posted") == "posted"]
            revenue = sum((decimal(row.get("amount")) for row in sales), Decimal(0))
            complete = all(row.get("cost") is not None and decimal(row["cost"]) > 0 for row in sales)
            costs = sum((decimal(row.get("cost")) for row in sales), Decimal(0)) if complete else None
            operating = sum(int(row.get("amount_paise", 0)) for row in expenses) / 100
            gross = money(revenue - costs) if costs is not None else None
            net = money(decimal(gross) - decimal(operating)) if gross is not None else None
            prefix = f"{scope}/{period}"
            compare(prefix + ": sales", report.revenue_ex_tax, money(revenue))
            compare(prefix + ": cogs", report.cogs, money(costs) if costs is not None else None)
            compare(prefix + ": gross", report.gross_profit, gross)
            compare(prefix + ": expenses", report.operating_expenses, operating)
            compare(prefix + ": net", report.net_operating_profit, net)
            compare(prefix + ": category sales", sum(decimal(row["sales"]) for row in report.categories), report.revenue_ex_tax)
            compare(prefix + ": daily sales", sum(decimal(row["sales"]) for row in report.daily), report.revenue_ex_tax)
            # Collections follow payment date, and need not equal invoiced revenue.
            if report.collections_complete:
                expected_receipts = sum((decimal(bill.get("total", 0)) for bill in rows["bills"]
                    if matches(bill) and report.start_date <= str(bill.get("recorded_date", "")) <= report.end_date
                    and bill.get("payment_mode") in {"cash", "upi", "card", "bank"}), Decimal(0))
                expected_receipts += sum((decimal(row.get("amount", 0)) for row in rows["transactions"]
                    if matches(row) and (not row.get("bill_id") or is_customer_receipt(row))
                    and report.start_date <= str(row.get("recorded_date", "")) <= report.end_date
                    and row.get("payment_method") in {"cash", "upi", "card", "bank"}), Decimal(0))
                compare(prefix + ": collected by payment date", report.payments_collected, money(expected_receipts))
                compare(prefix + ": payment method totals", sum(decimal(report.payments.get(key, 0)) for key in ("cash", "upi", "card", "bank")), report.payments_collected)
            contributions = [row for row in report.category_profitability if row["kind"] != "total"]
            compare(prefix + ": category contribution sales", sum(decimal(row["sales"]) for row in contributions), report.revenue_ex_tax)
            compare(prefix + ": category operating profit", sum(decimal(row["profit"]) for row in contributions) if all(row["profit"] is not None for row in contributions) else None, net)
            if net is not None:
                compare(prefix + ": daily profit", sum(decimal(row["profit"]) for row in report.daily), net)
            summaries.append({"scope": scope, "period": period, "sales": report.revenue_ex_tax, "costs_complete": complete, "net_profit": report.net_operating_profit})
    result = {"read_only": True, "database_writes": 0, "checks": checks, "mismatch_count": len(mismatches), "mismatches": mismatches, "incomplete_invoice_history_count": incomplete, "summaries": summaries, "tax_history_note": "Saved tax amounts reconcile; historical per-item tax rates are not stored by the current schema."}
    destination = Path(__file__).resolve().parents[1] / "docs/qa/admin-dashboard/financial-math-validation.json"
    destination.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("read_only", "database_writes", "checks", "mismatch_count", "incomplete_invoice_history_count")}))
    if mismatches:
        print(json.dumps(mismatches[:5], default=str))
        raise SystemExit(1)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    asyncio.run(main())
