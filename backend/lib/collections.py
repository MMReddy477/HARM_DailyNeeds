"""Read-side separation of invoice revenue, receipts and as-of credit balances.

Customer-payment records are recognized only by an explicit transaction type and
invoice reference. The existing app has no writer for that record type; absent a
verified receipt ledger, customer dues remain unavailable.
"""
from collections import defaultdict
from .money import allocate_money, decimal, money

RECEIPT_TYPES = {"customer-payment", "customer_payment"}
METHODS = {"cash", "upi", "card", "bank"}


def is_customer_receipt(row):
    return row.get("type") in RECEIPT_TYPES


def collection_summary(bills, transactions, start, end, as_of, category=None):
    invoices = {str(row.get("id")): row for row in bills}
    receipts = [row for row in transactions if is_customer_receipt(row)]
    source_verified = bool(receipts)
    weights = defaultdict(dict)
    for row in transactions:
        if row.get("bill_id") and not is_customer_receipt(row):
            key, name = str(row["bill_id"]), str(row.get("category") or "Services")
            weights[key][name] = weights[key].get(name, decimal(0)) + decimal(row.get("amount", 0))

    def portion(value, bill_id):
        if category is None:
            return decimal(value)
        return allocate_money(value, weights.get(str(bill_id), {})).get(category, decimal(0))

    payments = {key: decimal(0) for key in (*sorted(METHODS), "credit", "unknown")}
    valid, paid = True, defaultdict(lambda: decimal(0))
    credit_history = False
    for bill in bills:
        day = str(bill.get("recorded_date", ""))
        method = str(bill.get("payment_mode") or "unknown").lower()
        if method == "credit" and day <= as_of:
            credit_history = True
        if start <= day <= end:
            key = method if method in payments else "unknown"
            payments[key] += portion(bill.get("total", 0), bill.get("id"))
            if key == "unknown":
                valid = False
    for row in transactions:
        day = str(row.get("recorded_date", ""))
        method = str(row.get("payment_method") or "unknown").lower()
        if is_customer_receipt(row):
            bill = invoices.get(str(row.get("bill_id", "")))
            if not bill or bill.get("payment_mode") != "credit" or method not in METHODS or decimal(row.get("amount", 0)) <= 0 or day < str(bill.get("recorded_date", "")):
                valid = False
                continue
            if day <= as_of:
                paid[str(bill["id"])] += decimal(row["amount"])
            if start <= day <= end and day <= as_of:
                payments[method] += portion(row["amount"], bill["id"])
        elif not row.get("bill_id") and start <= day <= end and (category is None or str(row.get("category") or "Services") == category):
            key = method if method in payments else "unknown"
            payments[key] += decimal(row.get("amount", 0))
            if key == "unknown":
                valid = False
    dues = decimal(0)
    for bill in bills:
        if bill.get("payment_mode") == "credit" and str(bill.get("recorded_date", "")) <= as_of:
            remaining = decimal(bill.get("total", 0)) - paid[str(bill["id"])]
            if remaining < 0:
                valid = False
            dues += portion(max(decimal(0), remaining), bill["id"])
    complete = valid and (not credit_history or source_verified)
    return {"payments": {key: money(value) for key, value in payments.items()}, "payments_collected": money(sum(payments[key] for key in METHODS)) if complete else None, "collections_complete": complete, "customer_dues": money(dues) if source_verified and valid else None, "customer_receipts_available": source_verified, "customer_dues_as_of": as_of}
