"""Category operating contributions with explicit shared/unallocated expenses."""
from collections import defaultdict
from .money import decimal, money

LABELS = {"stationery": "Stationery", "xerox": "Xerox", "gifts": "Gifts", "milk": "Milk", "other": "Other"}


def _expense_group(name):
    name = name.strip().lower()
    if name in {"stationery", "note books", "notebooks", "school supplies", "office supplies", "school & office supplies"}:
        return "stationery"
    if name in {"xerox", "printing", "services", "xerox & printing"}:
        return "xerox"
    if name in {"gift shop", "gifts", "gifts & fancy"}:
        return "gifts"
    if name in {"milk", "dairy", "milk & dairy", "milk, dairy & drinks"}:
        return "milk"
    return "other"


def category_profitability(transactions, expenses, group_for, selected_category=None):
    groups = {key: {"key": key, "category": label, "sales": decimal(0), "gross": decimal(0), "expenses": decimal(0), "complete": True} for key, label in LABELS.items()}
    memberships = defaultdict(set)
    for row in transactions:
        group = group_for(row)
        key = "stationery" if group == "school_supplies" else group if group in LABELS else "other"
        data = groups[key]
        data["sales"] += decimal(row.get("amount", 0))
        name = str(row.get("category") or "Services")
        memberships[name].add(key)
        try:
            cost = decimal(row.get("cost"))
            known = cost > 0
        except (ValueError, TypeError, ArithmeticError):
            known = False
        if known:
            data["gross"] += decimal(row.get("amount", 0)) - cost
        else:
            data["complete"] = False
    shared, unassigned = decimal(0), decimal(0)
    for expense in expenses:
        if expense.get("status", "posted") != "posted":
            continue
        name = str(expense.get("business_category") or "")
        amount = decimal(expense.get("amount_paise", 0)) / 100
        if not name:
            if selected_category:
                unassigned += amount
            else:
                shared += amount
            continue
        if selected_category and name != selected_category:
            continue
        candidates = memberships.get(name, set())
        if len(candidates) > 1:
            shared += amount
        else:
            key = next(iter(candidates)) if candidates else _expense_group(name)
            groups[key]["expenses"] += amount
    result = []
    for key, data in groups.items():
        if key == "other" and not data["sales"] and not data["expenses"] and data["complete"]:
            continue
        contribution = data["gross"] - data["expenses"] if data["complete"] else None
        result.append({"key": key, "category": data["category"], "sales": money(data["sales"]), "expenses": money(data["expenses"]), "profit": money(contribution) if contribution is not None else None, "margin_pct": money(contribution / data["sales"] * 100) if contribution is not None and data["sales"] else None, "kind": "category"})
    if shared or unassigned:
        result.append({"key": "shared", "category": "Shared / unallocated", "sales": 0, "expenses": money(shared + unassigned), "profit": None if unassigned else money(-shared), "margin_pct": None, "kind": "shared"})
    total_sales = sum((decimal(row["sales"]) for row in result), decimal(0))
    known = all(row["profit"] is not None for row in result)
    total_profit = sum((decimal(row["profit"]) for row in result), decimal(0)) if known else None
    result.append({"key": "total", "category": "Total", "sales": money(total_sales), "profit": money(total_profit) if known else None, "margin_pct": money(total_profit / total_sales * 100) if known and total_sales else None, "kind": "total"})
    return result
