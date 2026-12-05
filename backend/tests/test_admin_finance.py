from io import BytesIO
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from routers import admin_finance
from routers.admin_finance import (
    LedgerEntry,
    _alert_specs,
    _daily_close_snapshot,
    _ledger_items,
    _paise,
    list_expenses,
    export_transaction_ledger_xlsx,
)
from routers.admin_ops import _operating_expenses_paise


def test_money_is_converted_to_integer_paise():
    assert _paise(Decimal("129.35")) == 12935


def test_expense_totals_exclude_unallocated_costs_from_category_views():
    expenses = [
        {"amount_paise": 12000, "status": "posted", "business_category": "Dairy"},
        {"amount_paise": 5000, "status": "posted", "business_category": ""},
        {"amount_paise": 2000, "status": "reversed", "business_category": "Dairy"},
        {"amount_paise": -3000, "status": "posted", "business_category": "Dairy"},
    ]

    assert _operating_expenses_paise(expenses) == 14000
    assert _operating_expenses_paise(expenses, "Dairy") == 9000


@pytest.mark.asyncio
async def test_ledger_does_not_duplicate_pos_line_items_and_applies_filters(monkeypatch):
    created = datetime(2026, 2, 1, tzinfo=timezone.utc)
    records = {
        "bills": [
            {
                "id": "bill-1",
                "number": "H-1",
                "recorded_date": "2026-02-01",
                "created_at": created,
                "items": [{}],
                "subtotal": 100,
                "tax": 18,
                "total": 118,
                "payment_mode": "cash",
            }
        ],
        "transactions": [
            {
                "id": "line-1",
                "bill_id": "bill-1",
                "type": "sale",
                "amount": 100,
                "recorded_date": "2026-02-01",
                "created_at": created,
            },
            {
                "id": "sale-2",
                "type": "sale",
                "amount": 20,
                "recorded_date": "2026-02-02",
                "created_at": created,
            },
        ],
        "purchases": [],
        "expenses": [
            {
                "id": "expense-1",
                "amount_paise": 5000,
                "category": "Rent",
                "occurred_on": "2026-02-01",
                "created_at": created,
                "entry_type": "expense",
            },
            {
                "id": "reversal:expense-1",
                "amount_paise": -5000,
                "category": "Rent",
                "occurred_on": "2026-02-02",
                "created_at": created,
                "entry_type": "expense_reversal",
                "original_expense_id": "expense-1",
                "reversal_reason": "Duplicate entry",
            },
        ],
    }

    async def fake_all(collection, query=None):
        rows = records[collection]
        if collection in {"bills", "transactions"}:
            return [{"recorded_date": "2026-02-01", **row} for row in rows]
        return rows

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    entries = await _ledger_items()

    assert len(entries) == 4
    assert [entry.transaction_type for entry in entries].count("retail_sale") == 1
    expense_entries = [entry for entry in entries if entry.source == "expense"]
    assert sorted(entry.amount for entry in expense_entries) == [-50, 50]
    assert {entry.id: entry.status for entry in expense_entries} == {
        "expense-1": "reversed",
        "reversal:expense-1": "reversal",
    }
    assert [entry.id for entry in await _ledger_items(
        start_date=date(2026, 2, 2),
        end_date=date(2026, 2, 2),
        transaction_type="sale",
        search="sale-2",
    )] == ["sale-2"]


@pytest.mark.asyncio
async def test_excel_export_keeps_amount_numeric_and_sanitizes_formula_text(monkeypatch):
    entry = LedgerEntry(
        id="=1+2",
        occurred_on="2026-02-01",
        created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
        transaction_type="operating_expense",
        description="@malicious",
        amount=-12.5,
        source="expense",
    )

    async def fake_ledger_items(**kwargs):
        return [entry]

    monkeypatch.setattr(admin_finance, "_ledger_items", fake_ledger_items)
    response = await export_transaction_ledger_xlsx(owner={})
    workbook = load_workbook(BytesIO(response.body), data_only=False)
    sheet = workbook.active

    assert response.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert sheet["A2"].value == "'=1+2"
    assert sheet["E2"].value == "'@malicious"
    assert sheet["H2"].value == -12.5


@pytest.mark.asyncio
async def test_filtered_expense_list_still_marks_reversed_original(monkeypatch):
    original = {
        "id": "expense-1",
        "amount_paise": 5000,
        "category": "Rent",
        "occurred_on": "2026-02-01",
        "created_at": datetime(2026, 2, 1, tzinfo=timezone.utc),
        "entry_type": "expense",
        "status": "posted",
    }
    reversal = {
        "id": "reversal:expense-1",
        "amount_paise": -5000,
        "category": "Rent",
        "occurred_on": "2026-02-03",
        "created_at": datetime(2026, 2, 3, tzinfo=timezone.utc),
        "entry_type": "expense_reversal",
        "original_expense_id": "expense-1",
    }

    class Cursor:
        def __init__(self, rows):
            self.rows = rows

        def sort(self, *args):
            return self

        async def to_list(self, limit):
            return self.rows[:limit]

    class Expenses:
        def find(self, query, projection):
            return Cursor([reversal] if query.get("entry_type") else [original])

    monkeypatch.setattr(admin_finance.db, "expenses", Expenses())
    listed = await list_expenses(
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 1),
        owner={},
    )

    assert len(listed) == 1
    assert listed[0].status == "reversed"


def test_alerts_do_not_label_new_products_as_slow_or_dead_stock():
    today = date(2026, 2, 1)
    alerts = _alert_specs(
        [
            {
                "id": "new",
                "name": "New product",
                "stock": 10,
                "reorder_level": 2,
                "created_at": "2026-01-30T00:00:00+00:00",
                "expiry_date": "2026-02-05",
            },
            {
                "id": "empty",
                "name": "Empty product",
                "stock": 0,
                "created_at": "2025-01-01T00:00:00+00:00",
                "expiry_date": "2026-01-31",
            },
        ],
        sales_30={},
        sales_90={},
        today=today,
    )
    kinds = [(item["product_id"], item["kind"]) for item in alerts]

    assert ("new", "expiring") in kinds
    assert ("new", "dead_stock") not in kinds
    assert ("new", "slow_moving") not in kinds
    assert ("empty", "out_of_stock") in kinds
    assert ("empty", "expired") in kinds
    alert_ids = [f"{kind}:{product_id}" for product_id, kind in kinds]
    assert len(alert_ids) == len(set(alert_ids))


@pytest.mark.asyncio
async def test_daily_close_calculates_cash_and_preserves_known_data_limitations(monkeypatch):
    records = {
        "purchases": [],
        "bills": [
            {"total": 118, "payment_mode": "cash"},
            {"total": 50, "payment_mode": "upi"},
        ],
        "transactions": [
            {"amount": 100, "cost": 60, "bill_id": "bill-1"},
            {"amount": 25, "cost": 10, "payment_method": "cash"},
        ],
        "expenses": [
            {"amount_paise": 5000, "payment_method": "cash", "status": "posted"},
            {"amount_paise": 1000, "payment_method": "upi", "status": "posted"},
        ],
    }

    async def fake_all(collection, query=None):
        rows = records[collection]
        if collection in {"bills", "transactions"}:
            return [{"recorded_date": "2026-02-01", **row} for row in rows]
        return rows

    class Closings:
        async def find_one(self, query, projection):
            return None

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    monkeypatch.setattr(admin_finance.db, "closings", Closings())
    snapshot = await _daily_close_snapshot(date(2026, 2, 1), opening_cash=100)

    assert snapshot["cash_sales"] == 143
    assert snapshot["cash_sales_complete"] is True
    assert snapshot["expected_cash_available"] is True
    assert snapshot["cash_expenses"] == 50
    assert snapshot["expected_closing_cash"] == 193
    assert snapshot["operating_expenses"] == 60
    assert snapshot["net_operating_profit"] == -5
    assert "Cash closing is an operational estimate; it is not finalized accounting." in snapshot["limitations"]


@pytest.mark.asyncio
async def test_daily_close_does_not_assume_unrecorded_payment_method_is_cash(monkeypatch):
    records = {
        "purchases": [],
        "bills": [{"total": 50}],
        "transactions": [{"amount": 25, "cost": 10}],
        "expenses": [],
    }

    async def fake_all(collection, query=None):
        rows = records[collection]
        if collection in {"bills", "transactions"}:
            return [{"recorded_date": "2026-02-01", **row} for row in rows]
        return rows

    class Closings:
        async def find_one(self, query, projection):
            return None

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    monkeypatch.setattr(admin_finance.db, "closings", Closings())
    snapshot = await _daily_close_snapshot(date(2026, 2, 1), opening_cash=100)

    assert snapshot["cash_sales"] is None
    assert snapshot["cash_sales_complete"] is False
    assert snapshot["expected_cash_available"] is False
    assert snapshot["unknown_payment_count"] == 2
    assert snapshot["expected_closing_cash"] is None
    assert snapshot["cash_difference"] is None
    assert snapshot["net_operating_profit"] == 15


@pytest.mark.asyncio
async def test_daily_close_requires_recorded_opening_cash_for_expected_balance(monkeypatch):
    async def fake_all(collection, query=None):
        return []

    class Closings:
        async def find_one(self, query, projection):
            return None

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    monkeypatch.setattr(admin_finance.db, "closings", Closings())
    snapshot = await _daily_close_snapshot(date(2026, 2, 1))

    assert snapshot["opening_cash"] is None
    assert snapshot["expected_closing_cash"] is None
    assert snapshot["expected_cash_available"] is False
