from datetime import date, datetime
import pytest

from routers.admin_ops import (
    _dashboard_dates,
    _financial_totals,
    _month_at_offset,
    _parse_activity_datetime,
)


def test_gst_is_reported_separately_from_revenue_and_profit():
    result = _financial_totals(
        [
            {
                "id": "line-1",
                "type": "sale",
                "amount": 100,
                "cost": 60,
                "category": "Stationery",
                "bill_id": "bill-1",
            }
        ],
        [
            {
                "id": "bill-1",
                "subtotal": 100,
                "tax": 18,
                "total": 118,
                "payment_mode": "upi",
            }
        ],
        None,
    )

    assert result["revenue_ex_tax"] == 100
    assert result["revenue_incl_tax"] == 118
    assert result["tax_collected"] == 18
    assert result["cogs"] == 60
    assert result["gross_profit"] == 40
    assert result["payments"]["upi"] == 118


def test_category_report_allocates_only_matching_bill_sales_and_tax():
    transactions = [
        {
            "type": "sale",
            "amount": 75,
            "cost": 45,
            "category": "Stationery",
            "bill_id": "bill-1",
        },
        {
            "type": "sale",
            "amount": 25,
            "cost": 10,
            "category": "Daily Needs",
            "bill_id": "bill-1",
        },
    ]
    bills = [
        {
            "id": "bill-1",
            "subtotal": 100,
            "tax": 18,
            "total": 118,
            "payment_mode": "cash",
        }
    ]

    result = _financial_totals(transactions, bills, "Stationery")

    assert result["revenue_ex_tax"] == 75
    assert result["tax_collected"] == 13.5
    assert result["payments"]["cash"] == 88.5
    assert result["gross_profit"] == 30


def test_missing_direct_cost_makes_profit_unavailable_instead_of_zero():
    result = _financial_totals(
        [
            {"type": "sale", "amount": 100, "cost": 60, "category": "Stationery"},
            {"type": "xerox-bw", "amount": 20, "cost": 0, "category": "Services"},
        ],
        [],
        None,
    )

    assert result["revenue_ex_tax"] == 120
    assert result["costs_complete"] is False
    assert result["missing_cost_count"] == 1
    assert result["cogs"] is None
    assert result["gross_profit"] is None


def test_empty_period_has_complete_zero_cost_totals():
    result = _financial_totals([], [], None)

    assert result["costs_complete"] is True
    assert result["missing_cost_count"] == 0
    assert result["cogs"] == 0
    assert result["gross_profit"] == 0


def test_missing_bill_payment_method_is_reported_as_unknown():
    result = _financial_totals(
        [{"type": "sale", "amount": 100, "cost": 60, "bill_id": "bill-1"}],
        [{"id": "bill-1", "subtotal": 100, "total": 118}],
        None,
    )

    assert result["payments"]["unknown"] == 118
    assert result["payments"]["cash"] == 0


def test_manual_payments_are_included_once_and_unknown_methods_remain_explicit():
    result = _financial_totals([
        {"type": "sale", "amount": 100, "cost": 60, "bill_id": "b1"},
        {"type": "sale", "amount": 25, "cost": 10, "payment_method": "upi"},
        {"type": "xerox-bw", "amount": 10, "cost": 3},
    ], [{"id": "b1", "subtotal": 100, "tax": 18, "total": 118, "payment_mode": "cash"}], None)
    assert result["revenue_ex_tax"] == 135
    assert result["payments"] == {"cash": 118, "upi": 25, "card": 0, "bank": 0, "credit": 0, "unknown": 10}


def test_dashboard_date_ranges_use_calendar_weeks_and_months():
    today = date(2026, 3, 31)

    assert _dashboard_dates("this_week", today, None, None) == (
        date(2026, 3, 30),
        today,
    )
    assert _dashboard_dates("last_week", today, None, None) == (
        date(2026, 3, 23),
        date(2026, 3, 29),
    )
    assert _dashboard_dates("last_month", today, None, None) == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )
    assert _dashboard_dates("this_quarter", today, None, None) == (
        date(2026, 1, 1),
        today,
    )
    assert _dashboard_dates("last_quarter", today, None, None) == (
        date(2025, 10, 1),
        date(2025, 12, 31),
    )
    assert _dashboard_dates(
        "custom", today, date(2026, 3, 1), date(2026, 3, 31)
    ) == (date(2026, 3, 1), date(2026, 3, 31))


@pytest.mark.parametrize("current,last_day", [(date(2026, 12, 1), 31), (date(2026, 4, 15), 30), (date(2026, 2, 1), 28), (date(2028, 2, 4), 29)])
def test_monthly_report_covers_complete_calendar_month(current, last_day):
    assert _dashboard_dates("this_month", current, None, None) == (current.replace(day=1), current.replace(day=last_day))


def test_monthly_overview_uses_distinct_calendar_months():
    now = datetime(2026, 3, 31)

    assert [_month_at_offset(now, offset) for offset in range(5, -1, -1)] == [
        "2025-10",
        "2025-11",
        "2025-12",
        "2026-01",
        "2026-02",
        "2026-03",
    ]


def test_activity_timestamps_accept_supabase_iso_strings():
    parsed = _parse_activity_datetime("2026-03-31T12:45:00Z")

    assert parsed is not None
    assert parsed.isoformat() == "2026-03-31T12:45:00+00:00"


@pytest.mark.asyncio
async def test_dashboard_reads_each_source_once_and_preserves_period_and_demo_isolation(monkeypatch):
    from types import SimpleNamespace
    from lib.supabase_db import _matches
    from routers import admin_ops

    calls = []

    class Collection:
        def __init__(self, name, rows):
            self.name, self.rows = name, rows

        def find(self, query, projection):
            calls.append(self.name)
            rows = [row for row in self.rows if _matches(row, query)]

            async def to_list(limit):
                return rows[:limit]

            return SimpleNamespace(to_list=to_list)

        async def count_documents(self, query):
            calls.append(self.name)
            return sum(_matches(row, query) for row in self.rows)

    transactions = [
        {"id": "current", "recorded_date": "2026-11-10", "type": "sale", "amount": 100, "cost": 60, "category": "Stationery"},
        {"id": "previous", "recorded_date": "2026-10-15", "type": "sale", "amount": 50, "cost": 30, "category": "Stationery"},
        {"id": "demo", "recorded_date": "2026-11-11", "type": "sale", "amount": 9000, "cost": 5000, "is_demo": True},
    ]
    collections = {
        "transactions": transactions, "bills": [],
        "expenses": [{"occurred_on": "2026-11-12", "amount_paise": 1000, "status": "posted"}],
        "products": [{"id": "p1", "stock": 2, "cost_price": 10, "reorder_level": 1}],
        "print_orders": [{"status": "printing"}],
    }
    monkeypatch.setattr(admin_ops, "db", SimpleNamespace(**{name: Collection(name, rows) for name, rows in collections.items()}))
    result = await admin_ops.dashboard_report(period="custom", start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), exclude_demo=True, owner={"id": "owner"})
    assert sorted(calls) == sorted(collections)
    assert result.revenue_ex_tax == 100
    assert result.gross_profit == 40
    assert result.operating_expenses == 10
    assert result.net_operating_profit == 30
    assert result.revenue_change_pct == 100
    assert result.inventory_value == 20
    assert result.pending_print_orders == 1
