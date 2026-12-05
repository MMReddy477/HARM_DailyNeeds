"""Read-only local dashboard audit. Never prints credentials or customer records."""
import asyncio
import json
from decimal import Decimal
from pathlib import Path

from lib.db import db, verify_connection
from routers.admin_ops import dashboard_report


async def main():
    await verify_connection()
    counts = {}
    records = {}
    for name in ("products", "bills", "transactions", "expenses", "print_orders", "milk_batches", "daily_closings"):
        rows = await getattr(db, name).find({}).to_list(50000)
        records[name] = rows
        counts[name] = {"count": len(rows), "demo": sum(bool(row.get("is_demo")) for row in rows)}
    scopes = {}
    for scope in ("business", "demo"):
        report = await dashboard_report(period="this_year", demo_only=scope == "demo", exclude_demo=scope == "business", owner={"id": "read-only-qa"})
        sales = [row for row in records["transactions"] if bool(row.get("is_demo")) == (scope == "demo") and report.start_date <= str(row.get("recorded_date", "")) <= report.end_date]
        expected = sum((Decimal(str(row.get("amount", 0))) for row in sales), Decimal(0))
        assert Decimal(str(report.revenue_ex_tax)) == expected.quantize(Decimal("0.01"))
        assert report.transaction_count == len(sales)
        scopes[scope] = {key: getattr(report, key) for key in ("revenue_ex_tax", "gross_profit", "operating_expenses", "net_operating_profit", "missing_cost_count", "inventory_missing_cost_count", "transaction_count")}
    numbers = [row["number"] for row in records["bills"] if row.get("number")]
    assert len(numbers) == len(set(numbers)), "Duplicate invoice numbers need review"
    result = {"read_only": True, "source": "Live Supabase via backend document adapter", "counts": counts, "scopes": scopes, "revenue_matches_transaction_records": True, "duplicate_invoice_numbers": 0, "database_writes": 0}
    destination = Path(__file__).resolve().parents[1] / "docs/qa/admin-dashboard/live-data-validation.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    asyncio.run(main())
