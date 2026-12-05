"""INR arithmetic matching PostgreSQL numeric round(..., 2)."""
from decimal import Decimal, ROUND_HALF_UP

PAISE = Decimal("0.01")


def decimal(value) -> Decimal:
    amount = Decimal(str(value if value is not None else 0))
    if not amount.is_finite():
        raise ValueError("Money must be finite")
    return amount


def rounded(value) -> Decimal:
    return decimal(value).quantize(PAISE, rounding=ROUND_HALF_UP)


def money(value) -> float:
    return float(rounded(value))


def invoice_totals(items, tax_percent):
    subtotal = sum((rounded(decimal(item.price) * item.qty) for item in items), Decimal(0))
    cost = sum((rounded(decimal(item.cost) * item.qty) for item in items), Decimal(0))
    tax = rounded(subtotal * decimal(tax_percent) / 100)
    return {"subtotal": money(subtotal), "tax": money(tax), "total": money(subtotal + tax), "profit": money(subtotal - cost)}


def allocate_money(total, weights: dict[str, Decimal]) -> dict[str, Decimal]:
    """Allocate whole paise deterministically; category amounts sum to the invoice."""
    positive = {key: decimal(value) for key, value in weights.items() if decimal(value) > 0}
    denominator = sum(positive.values(), Decimal(0))
    if not denominator:
        return {}
    paise = int(rounded(total) * 100)
    sign = -1 if paise < 0 else 1
    exact = {key: abs(paise) * value / denominator for key, value in positive.items()}
    allocated = {key: int(value) for key, value in exact.items()}
    remainder = abs(paise) - sum(allocated.values())
    for key in sorted(exact, key=lambda key: (-(exact[key] - allocated[key]), key))[:remainder]:
        allocated[key] += 1
    return {key: Decimal(value * sign) / 100 for key, value in allocated.items()}


def purchase_costs(stock, current_cost, quantity, total):
    """Preserve old inventory cost when a new receipt has a different unit price."""
    precision = Decimal("0.00000001")
    old_stock = max(0, int(stock))
    receipt_total = rounded(total)
    unit_cost = receipt_total / quantity
    if old_stock and decimal(current_cost) <= 0:
        average = Decimal(0)  # Existing stock has no cost history; do not invent it.
    else:
        average = (decimal(current_cost) * old_stock + receipt_total) / (old_stock + quantity)
    return float(unit_cost.quantize(precision, rounding=ROUND_HALF_UP)), float(average.quantize(precision, rounding=ROUND_HALF_UP))
