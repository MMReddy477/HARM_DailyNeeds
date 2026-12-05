from decimal import Decimal
from lib.profitability import category_profitability


def group(row):
    return row.get("division", "other")


def test_category_contributions_and_shared_expenses_reconcile():
    sales = [
        {"amount": 100, "cost": 60, "division": "stationery", "category": "Stationery"},
        {"amount": 50, "cost": 30, "division": "school_supplies", "category": "Note Books"},
        {"amount": 20, "cost": 5, "division": "xerox", "category": "Services"},
        {"amount": 10, "cost": 3, "division": "daily_needs", "category": "Daily Needs"},
    ]
    expenses = [
        {"amount_paise": 500, "business_category": "Stationery"},
        {"amount_paise": 1250},
        {"amount_paise": 99999, "status": "draft"},
    ]
    result = category_profitability(sales, expenses, group)
    by_key = {row["key"]: row for row in result}
    assert by_key["stationery"]["sales"] == 150
    assert by_key["stationery"]["profit"] == 55
    assert by_key["other"]["profit"] == 7
    assert by_key["shared"]["profit"] == -12.5
    assert by_key["total"]["sales"] == 180
    assert by_key["total"]["profit"] == 64.5
    assert sum(Decimal(str(row["profit"])) for row in result[:-1]) == Decimal("64.5")


def test_missing_sale_cost_cannot_turn_into_confirmed_zero_profit():
    result = category_profitability([{"amount": 50, "cost": None, "division": "xerox"}], [], group)
    assert next(row for row in result if row["key"] == "xerox")["profit"] is None
    assert result[-1]["profit"] is None


def test_selected_category_does_not_guess_shared_expense_allocation():
    sale = {"amount": 100, "cost": 60, "division": "stationery", "category": "Stationery"}
    result = category_profitability([sale], [{"amount_paise": 1000}], group, "Stationery")
    assert result[-1]["profit"] is None
    assert next(row for row in result if row["key"] == "shared")["profit"] is None


def test_shared_expense_and_reversal_cancel_without_false_missing_allocation():
    sale = {"amount": 100, "cost": 60, "division": "stationery", "category": "Stationery"}
    result = category_profitability([sale], [{"amount_paise": 1000}, {"amount_paise": -1000}], group, "Stationery")
    assert result[-1]["profit"] == 40
    assert not any(row["key"] == "shared" for row in result)
