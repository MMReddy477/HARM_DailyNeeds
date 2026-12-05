"""Add labeled, repeatable dashboard examples without replacing existing records.

Run without --apply for a preview. --apply inserts missing DEMO records only.
Historical examples never modify product stock, buying costs, or owner accounts.
"""
import argparse
import asyncio
import json
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from lib.db import db
from lib.supabase_client import supabase_request
from models.admin_finance import ExpenseRecord
from models.extras import Bill, BillLine, StoreSettings
from models.ops import Transaction

IST = ZoneInfo("Asia/Kolkata")
BATCH = "demo-dashboard-v1"


def build_documents(products: list[dict], as_of: date, days: int = 60) -> list[dict]:
    documents = []

    def add(collection: str, doc: dict):
        doc.update(is_demo=True, demo_batch=BATCH)
        documents.append({"collection_name": collection, "document_id": doc["id"], "data": doc})

    groups = [("Stationery", 2200), ("Note Books", 2500), ("Milk & Dairy", 4000), ("Gift Shop", 1600), ("Daily Needs", 1500), ("Services", 700)]
    for offset in range(days):
        recorded = as_of - timedelta(days=offset)
        for index, (category, daily_target) in enumerate(groups):
            product = next((item for item in products if item.get("category") == category and float(item.get("price", 0)) > 0), None)
            unit_price = float(product["price"]) if product else 2.0
            unit_cost = float(product.get("cost_price", 0) or 0) if product else 0.8
            if unit_cost <= 0:
                unit_cost = round(unit_price * 0.72, 2)
            quantity = max(1, round(daily_target * (1 + offset % 7 * 0.04) / unit_price))
            amount = round(quantity * unit_price, 2)
            cost = round(quantity * unit_cost, 2)
            name = f"DEMO - {product['name'] if product else 'Xerox B&W'}"
            stamp = datetime.combine(recorded, time(9 + index, 15), IST).astimezone(timezone.utc)
            identifier = f"{BATCH}:{recorded.isoformat()}:{index}"
            mode = ["cash", "upi", "card"][index % 3]
            bill = Bill(id=identifier, number=f"DEMO-{recorded:%Y%m%d}-{index + 1:02d}", items=[BillLine(product_id=product["id"] if product else "", service="" if product else "xerox-bw", name=name, qty=quantity, price=unit_price, cost=unit_cost)], subtotal=amount, tax=0, total=amount, profit=round(amount - cost, 2), customer_name="DEMO walk-in", payment_mode=mode, recorded_date=recorded.isoformat(), created_at=stamp)
            add("bills", bill.model_dump(mode="json"))
            sale = Transaction(id=f"{identifier}:sale", type="sale" if product else "xerox-bw", amount=amount, quantity=quantity, description="DEMO historical example; no stock movement applied.", product_id=product["id"] if product else "", product_name=name, category=category, cost=cost, customer_name="DEMO walk-in", bill_id=identifier, recorded_date=recorded.isoformat(), created_at=stamp)
            sale_doc = sale.model_dump(mode="json")
            sale_doc["payment_method"] = mode
            add("transactions", sale_doc)

        amount_paise = (850 + offset % 7 * 25) * 100
        expense = ExpenseRecord(id=f"{BATCH}:{recorded.isoformat()}:expense", amount=amount_paise / 100, amount_paise=amount_paise, category="DEMO operating costs", payment_method="cash", occurred_on=recorded.isoformat(), vendor="DEMO supplier", reference=f"DEMO-EXP-{recorded:%Y%m%d}", note="Illustrative sample operating expense.", created_by=BATCH, created_at=datetime.combine(recorded, time(18), IST).astimezone(timezone.utc))
        add("expenses", expense.model_dump(mode="json"))

    settings = StoreSettings(daily_sales_target=15000, monthly_sales_target=500000).model_dump(mode="json")
    settings["id"] = "store"
    add("settings", settings)
    return documents


async def main(apply: bool, as_of: date):
    products = await db.products.find({}).to_list(100000)
    documents = build_documents(products, as_of)
    collections = {row["collection_name"] for row in documents}
    existing = {}
    for collection in collections:
        existing[collection] = {str(row["id"]): row for row in await getattr(db, collection).find({}).to_list(100000)}
    pending = []
    for row in documents:
        prior = existing[row["collection_name"]].get(row["document_id"])
        if prior is not None:
            if row["collection_name"] != "settings" and not (prior.get("is_demo") and prior.get("demo_batch") == BATCH):
                raise RuntimeError("A demo identifier belongs to a non-demo record; import stopped.")
            continue
        pending.append(row)
    summary = {"batch": BATCH, "as_of": as_of.isoformat(), "new_records": dict(Counter(row["collection_name"] for row in pending)), "existing_records_preserved": {key: len(value) for key, value in existing.items()}, "stock_modified": False, "applied": False}
    preview = Path(__file__).resolve().parents[1] / "docs" / "demo-data-import.json"
    preview.parent.mkdir(exist_ok=True)
    preview.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if apply and pending:
        await supabase_request("POST", "/rest/v1/harm_documents", service_role=True, params={"on_conflict": "collection_name,document_id"}, headers={"Prefer": "resolution=ignore-duplicates,return=minimal"}, json=pending)
        after = {}
        for collection in collections:
            after[collection] = {str(row["id"]): row for row in await getattr(db, collection).find({}).to_list(100000)}
            if any(after[collection].get(identifier) != original for identifier, original in existing[collection].items()):
                raise RuntimeError("An existing record changed during demo verification; inspect the import before proceeding.")
        if any(not after[row["collection_name"]].get(row["document_id"], {}).get("is_demo") for row in pending):
            raise RuntimeError("Not all demo records could be verified.")
        summary["verified_totals"] = {key: len(value) for key, value in after.items()}
        summary["applied"] = True
        preview.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    elif apply:
        summary["applied"] = True
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(IST).date())
    args = parser.parse_args()
    asyncio.run(main(args.apply, args.as_of))
