import json
from pathlib import Path
from types import SimpleNamespace
from decimal import Decimal
import pytest
from lib.money import allocate_money, invoice_totals, purchase_costs
from routers.admin_ops import _financial_totals

CASES = json.loads((Path(__file__).resolve().parents[2] / "tests/fixtures/money-cases.json").read_text())


@pytest.mark.parametrize("sample", CASES, ids=[row["name"] for row in CASES])
def test_invoice_uses_postgres_decimal_rounding(sample):
    result = invoice_totals([SimpleNamespace(**row) for row in sample["items"]], sample["tax_percent"])
    assert result == {key: sample[key] for key in ("subtotal", "tax", "total", "profit")}


def test_category_tax_and_collections_sum_exactly_to_invoice_with_one_paise_tax():
    transactions = [{"category": name, "bill_id": "b1", "amount": .1, "cost": .01} for name in ("A", "B", "C")]
    bills = [{"id": "b1", "subtotal": .3, "tax": .01, "total": .31, "payment_mode": "cash"}]
    reports = [_financial_totals(transactions, bills, name) for name in ("A", "B", "C")]
    assert sum(Decimal(str(row["tax_collected"])) for row in reports) == Decimal("0.01")
    assert sum(Decimal(str(row["payments"]["cash"])) for row in reports) == Decimal("0.31")
    assert sum(Decimal(str(row["gross_profit"])) for row in reports) == Decimal("0.27")
    assert allocate_money("0.01", {"A": Decimal(1), "B": Decimal(1), "C": Decimal(1)}) == {"A": Decimal("0.01"), "B": 0, "C": 0}


def test_purchase_keeps_inventory_value_and_fractional_unit_cost_precision():
    unit, average = purchase_costs(7, 8.25, 2, 18)
    assert unit == 9
    assert round(average * 9, 2) == 75.75
    unit, average = purchase_costs(0, 0, 3, 1)
    assert round(unit * 3, 2) == 1
    assert round(average * 3, 2) == 1
    assert purchase_costs(5, 0, 3, 12)[1] == 0  # Unknown old costs stay unknown.


@pytest.mark.parametrize("values", [{"price": float("nan")}, {"cost_price": -1}, {"stock": -1}])
def test_invalid_catalog_values_cannot_enter_calculations(values):
    from models.catalog import ProductUpdate
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        ProductUpdate(**values)


def test_bank_collections_remain_distinct_from_unknown_or_credit_sales():
    result = _financial_totals([{"amount": 80, "cost": 50, "payment_method": "bank"}], [], None)
    assert result["payments"]["bank"] == 80
    assert result["payments"]["unknown"] == 0
