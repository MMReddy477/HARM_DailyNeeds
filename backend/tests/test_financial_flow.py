"""Isolated application-flow reconciliation; never connects to live Supabase."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import pytest
from lib.supabase_db import _matches, _update_document
from models.extras import PurchaseCreate
from models.admin_finance import ExpenseCreate, ExpenseReversalRequest
from routers import admin_ops, admin_finance


class Collection:
    def __init__(self, rows=()):
        self.rows = deepcopy(list(rows))

    def find(self, query=None, projection=None):
        async def to_list(limit):
            return deepcopy([row for row in self.rows if _matches(row, query)][:limit])
        return SimpleNamespace(to_list=to_list)

    async def find_one(self, query, projection=None):
        return next((deepcopy(row) for row in self.rows if _matches(row, query)), None)

    async def count_documents(self, query):
        return sum(_matches(row, query) for row in self.rows)

    async def insert_one(self, row):
        self.rows.append(deepcopy(row))

    async def update_one(self, query, update):
        for index, row in enumerate(self.rows):
            if _matches(row, query):
                self.rows[index] = _update_document(row, update)
                break


def setup_records(monkeypatch):
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    day = now.date()
    product = {"id": "p1", "name": "Pen", "category": "Stationery", "stock": 7, "price": 19.99, "cost_price": 8.25, "reorder_level": 1}
    bill = {"id": "b1", "number": "TEST-1", "recorded_date": day.isoformat(), "created_at": now, "subtotal": 59.97, "tax": 3, "total": 62.97, "profit": 35.22, "payment_mode": "cash", "items": [{"product_id": "p1", "qty": 3, "price": 19.99, "cost": 8.25}]}
    sale = {"id": "b1-line-1", "bill_id": "b1", "recorded_date": day.isoformat(), "created_at": now, "type": "sale", "product_id": "p1", "product_name": "Pen", "category": "Stationery", "amount": 59.97, "cost": 24.75, "quantity": 3}
    database = SimpleNamespace(products=Collection([product]), bills=Collection([bill]), transactions=Collection([sale]), expenses=Collection(), purchases=Collection(), print_orders=Collection(), closings=Collection())
    monkeypatch.setattr(admin_ops, "db", database)
    monkeypatch.setattr(admin_finance, "db", database)
    return database, day


@pytest.mark.asyncio
@pytest.mark.parametrize("payment,expected_cash", [("cash", 139.72), ("upi", 157.72), ("unknown", None)])
async def test_sale_purchase_expense_dashboard_ledger_and_cash_reconcile(monkeypatch, payment, expected_cash):
    database, day = setup_records(monkeypatch)
    owner = {"id": "isolated-owner", "email": "owner@example.com"}
    await admin_ops.create_purchase(PurchaseCreate(product_id="p1", qty=2, cost_total=18, payment_method=payment), owner=owner)
    expense = await admin_finance.create_expense(ExpenseCreate(amount=Decimal("5.25"), category="Utilities", business_category="Stationery", payment_method="cash", occurred_on=day), owner=owner)

    async def report():
        return await admin_ops.dashboard_report(period="custom", start_date=day, end_date=day, exclude_demo=True, owner=owner)

    result = await report()
    assert result.revenue_ex_tax == 59.97
    assert result.cogs == 24.75
    assert result.gross_profit == 35.22
    assert result.operating_expenses == 5.25
    assert result.net_operating_profit == 29.97
    assert result.tax_collected == 3
    assert result.payments["cash"] == 62.97
    assert result.inventory_value == 75.75  # 7 x 8.25 + receipt 18, without revaluing old stock.
    assert database.products.rows[0]["stock"] == 9
    assert result.categories[0]["net_operating_profit"] == 29.97
    assert result.category_profitability[-1]["profit"] == result.net_operating_profit
    assert result.category_profitability[-1]["sales"] == result.revenue_ex_tax

    closing = await admin_finance._daily_close_snapshot(day, opening_cash=100)
    assert closing["expected_closing_cash"] == expected_cash
    assert closing["net_operating_profit"] == result.net_operating_profit
    if payment == "unknown":
        assert closing["expected_cash_available"] is False
    else:
        entries = await admin_finance._ledger_items(start_date=day, end_date=day)
        assert len(entries) == 3  # Bill line is not counted again.
        cash_movements = sum(Decimal(str(row.amount)) for row in entries if row.payment_method == "cash")
        assert Decimal(100) + cash_movements == Decimal(str(expected_cash))

    # A later catalog edit changes present stock valuation, while the sold cost,
    # recorded tax and the historical profit remain the sale-time snapshots.
    await database.products.update_one({"id": "p1"}, {"$set": {"price": 25, "cost_price": 10}})
    updated = await report()
    assert updated.inventory_value == 90
    assert updated.cogs == 24.75
    assert updated.net_operating_profit == 29.97
    assert updated.tax_collected == 3

    await admin_finance.reverse_expense(expense.id, ExpenseReversalRequest(reason="Duplicate utilities entry"), owner=owner)
    reversed_report = await report()
    assert reversed_report.operating_expenses == 0
    assert reversed_report.net_operating_profit == 35.22
    assert reversed_report.payments["cash"] == 62.97
    if payment != "unknown":
        reversed_cash = await admin_finance._daily_close_snapshot(day, opening_cash=100)
        assert reversed_cash["expected_closing_cash"] == float(Decimal(str(expected_cash)) + Decimal("5.25"))


@pytest.mark.asyncio
async def test_category_with_expense_and_no_sales_keeps_its_loss(monkeypatch):
    _, day = setup_records(monkeypatch)
    await admin_finance.create_expense(ExpenseCreate(amount=Decimal("5.25"), category="Delivery fee", business_category="Delivery", payment_method="cash", occurred_on=day), owner={"id": "owner"})
    result = await admin_ops.dashboard_report(period="custom", start_date=day, end_date=day, owner={"id": "owner"})
    categories = {row["category"]: row for row in result.categories}
    assert categories["Delivery"]["net_operating_profit"] == -5.25
    assert categories["Delivery"]["sales"] == 0
    assert sum(Decimal(str(row["net_operating_profit"])) for row in result.categories) == Decimal(str(result.net_operating_profit))


@pytest.mark.asyncio
async def test_credit_sale_and_next_day_upi_receipt_are_not_double_counted(monkeypatch):
    from datetime import date
    database, _ = setup_records(monkeypatch)
    database.bills.rows = [{"id": "credit-1", "number": "C-1", "recorded_date": "2026-11-01", "subtotal": 50, "tax": 0, "total": 50, "payment_mode": "credit", "items": []}]
    database.transactions.rows = [
        {"id": "sale-1", "bill_id": "credit-1", "type": "sale", "recorded_date": "2026-11-01", "amount": 50, "cost": 30, "category": "Stationery", "quantity": 1},
        {"id": "receipt-1", "bill_id": "credit-1", "type": "customer-payment", "recorded_date": "2026-11-02", "amount": 50, "payment_method": "upi"},
    ]
    first = await admin_ops.dashboard_report(period="custom", start_date=date(2026, 11, 1), end_date=date(2026, 11, 1), owner={"id": "owner"})
    next_day = await admin_ops.dashboard_report(period="custom", start_date=date(2026, 11, 2), end_date=date(2026, 11, 2), owner={"id": "owner"})
    assert (first.revenue_ex_tax, first.payments_collected, first.customer_dues) == (50, 0, 50)
    assert (next_day.revenue_ex_tax, next_day.payments_collected, next_day.customer_dues) == (0, 50, 0)
    assert next_day.payments["upi"] == 50
    assert next_day.net_operating_profit == 0
    closing = await admin_finance._daily_close_snapshot(date(2026, 11, 2), opening_cash=100)
    assert closing["upi_collections"] == 50
    assert closing["cash_sales"] == 0
    assert closing["expected_closing_cash"] == 100
    filtered = await admin_ops.dashboard_report(period="custom", start_date=date(2026, 11, 2), end_date=date(2026, 11, 2), category="Stationery", owner={"id": "owner"})
    assert filtered.payments_collected == 50
    ledger = await admin_finance._ledger_items(start_date=date(2026, 11, 2), end_date=date(2026, 11, 2))
    assert len(ledger) == 1 and ledger[0].transaction_type == "customer-payment"


@pytest.mark.asyncio
async def test_missing_customer_payment_source_does_not_invent_zero_dues(monkeypatch):
    database, day = setup_records(monkeypatch)
    database.bills.rows[0]["payment_mode"] = "credit"
    report = await admin_ops.dashboard_report(period="custom", start_date=day, end_date=day, owner={"id": "owner"})
    assert report.customer_receipts_available is False
    assert report.customer_dues is None
    assert report.payments_collected is None
