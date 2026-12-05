"""POS bills, bulk product updates and the admin overview (KPIs, charts, notifications)."""
import logging
import math
import hashlib
import json
import asyncio
from calendar import monthrange
import uuid
from datetime import date as Date, datetime, timedelta
from typing import List
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from lib.dates import today_iso
from lib.money import allocate_money, invoice_totals, decimal, money, purchase_costs
from lib.collections import collection_summary, is_customer_receipt
from lib.profitability import category_profitability
from lib.db import db
from lib.supabase_client import SupabaseError, supabase_request
from models.catalog import utcnow
from models.extras import (
    Bill,
    BillCreate,
    BulkUpdate,
    DashboardReport,
    Notice,
    Overview,
    Purchase,
    PurchaseCreate,
)
from routers.auth import require_owner

router = APIRouter(tags=["admin-ops"])
logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
SCHOOL_CATS = {"Stationery", "Note Books", "Office Supplies"}
BEVERAGE_SUBS = {"Soft Drinks", "Water Bottles", "Juices", "Energy Drinks"}
UNITS = [
    ("school", "School & Office Supplies"),
    ("dairy", "Dairy & Beverages"),
    ("gifts", "Gift Items"),
    ("xerox", "Xerox & Printing"),
    ("money", "Money Transfer"),
]


def _sum(rows: list[dict], key: str) -> float:
    return float(sum(float(r.get(key, 0) or 0) for r in rows))


def _parse_activity_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=ZoneInfo("UTC"))
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=ZoneInfo("UTC"))
    return None


def _month_at_offset(now: datetime, offset: int) -> str:
    month_index = now.year * 12 + now.month - 1 - offset
    year, month = divmod(month_index, 12)
    return f"{year:04d}-{month + 1:02d}"


def _dashboard_dates(
    period: str, today: Date, start_date: Date | None, end_date: Date | None
) -> tuple[Date, Date]:
    if period == "custom":
        if start_date is None or end_date is None or start_date > end_date:
            raise HTTPException(
                status_code=422,
                detail="Custom period requires valid start_date and end_date.",
            )
        if (end_date - start_date).days > 365:
            raise HTTPException(status_code=422, detail="Date range cannot exceed 366 days.")
        return start_date, end_date
    if start_date is not None or end_date is not None:
        raise HTTPException(
            status_code=422,
            detail="start_date and end_date are only valid for a custom period.",
        )
    if period == "today":
        return today, today
    if period == "yesterday":
        yesterday = today - timedelta(days=1)
        return yesterday, yesterday
    if period == "this_week":
        return today - timedelta(days=today.weekday()), today
    if period == "last_week":
        end = today - timedelta(days=today.weekday() + 1)
        return end - timedelta(days=6), end
    if period == "this_month":
        return today.replace(day=1), today.replace(day=monthrange(today.year, today.month)[1])
    if period == "last_month":
        first_this_month = today.replace(day=1)
        end = first_this_month - timedelta(days=1)
        return end.replace(day=1), end
    if period == "this_quarter":
        quarter_month = ((today.month - 1) // 3) * 3 + 1
        return today.replace(month=quarter_month, day=1), today
    if period == "last_quarter":
        this_quarter_month = ((today.month - 1) // 3) * 3 + 1
        end = today.replace(month=this_quarter_month, day=1) - timedelta(days=1)
        quarter_month = ((end.month - 1) // 3) * 3 + 1
        return end.replace(month=quarter_month, day=1), end
    if period == "this_year":
        return today.replace(month=1, day=1), today
    raise HTTPException(status_code=422, detail="Unsupported dashboard period.")


def _cost_is_recorded(row: dict) -> bool:
    try:
        cost = float(row.get("cost"))
        return math.isfinite(cost) and cost > 0
    except (TypeError, ValueError):
        return False


def _financial_totals(
    transactions: list[dict], bills: list[dict], category: str | None
) -> dict:
    relevant = [
        row
        for row in transactions
        if not is_customer_receipt(row) and (category is None or str(row.get("category") or "Services") == category)
    ]
    revenue = sum((decimal(row.get("amount", 0) or 0) for row in relevant), decimal(0))
    missing_cost_count = sum(1 for row in relevant if not _cost_is_recorded(row))
    costs_complete = missing_cost_count == 0
    known_cogs = sum(
        decimal(row["cost"]) for row in relevant if _cost_is_recorded(row)
    )
    by_bill: dict[str, dict] = {}
    for row in transactions:
        bill_id = row.get("bill_id")
        if bill_id and not is_customer_receipt(row):
            weights = by_bill.setdefault(str(bill_id), {})
            row_category = str(row.get("category") or "Services")
            weights[row_category] = weights.get(row_category, decimal(0)) + decimal(row.get("amount", 0) or 0)

    tax = decimal(0)
    payments = {
        "cash": decimal(0), "upi": decimal(0), "card": decimal(0), "bank": decimal(0), "credit": decimal(0), "unknown": decimal(0),
    }
    for bill in bills:
        bill_id = str(bill.get("id", ""))
        subtotal = decimal(bill.get("subtotal", 0) or 0)
        bill_tax = decimal(bill.get("tax", 0) or 0)
        bill_total = decimal(bill.get("total", 0) or 0)
        if category is not None:
            weights = dict(by_bill.get(bill_id, {}))
            if not weights.get(category):
                continue
            missing_sales = subtotal - sum(weights.values(), decimal(0))
            if missing_sales > 0:
                weights["__unallocated__"] = missing_sales
            bill_tax = allocate_money(bill_tax, weights).get(category, decimal(0))
            bill_total = allocate_money(bill_total, weights).get(category, decimal(0))
        tax += bill_tax
        mode = str(bill.get("payment_mode", "unknown")).lower()
        payment_key = mode if mode in payments else "unknown"
        payments[payment_key] += bill_total

    # Manual sales are not represented by bills. Unknown methods must remain
    # unknown, rather than disappearing from the payment reconciliation.
    for row in relevant:
        if not row.get("bill_id"):
            method = str(row.get("payment_method") or "unknown").lower()
            payments[method if method in payments else "unknown"] += decimal(row.get("amount", 0) or 0)

    return {
        "transactions": relevant,
        "revenue_ex_tax": money(revenue),
        "revenue_incl_tax": money(revenue + tax),
        "tax_collected": money(tax),
        "cogs": money(known_cogs) if costs_complete else None,
        "gross_profit": money(revenue - known_cogs) if costs_complete else None,
        "costs_complete": costs_complete,
        "missing_cost_count": missing_cost_count,
        "payments": {key: money(value) for key, value in payments.items()},
    }


def _operating_expenses_paise(
    expenses: list[dict], business_category: str | None = None
) -> int:
    return sum(
        int(expense.get("amount_paise", 0) or 0)
        for expense in expenses
        if expense.get("status", "posted") == "posted"
        and (
            business_category is None
            or expense.get("business_category") == business_category
        )
    )


@router.post("/bills", response_model=Bill, status_code=201)
async def create_bill(input: BillCreate, owner: dict = Depends(require_owner)):
    request_hash = hashlib.sha256(json.dumps(input.model_dump(exclude={"idempotency_key"}), sort_keys=True).encode()).hexdigest()
    key = f"{owner.get('id', '')}:{input.idempotency_key}" if input.idempotency_key else ""
    bill_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"harm-bill:{key}")) if key else str(uuid.uuid4())

    async def replay():
        existing = await db.bills.find_one({"id": bill_id}) if key else None
        if existing and existing.get("request_hash") != request_hash:
            raise HTTPException(status_code=409, detail="This billing key was already used for a different sale.")
        return Bill(**existing) if existing else None

    if saved := await replay():
        return saved
    settings = await db.settings.find_one({"id": "store"}) or {}
    tax_pct = float(settings.get("tax_percent", 0) or 0)
    lines = []
    # validate stock first so a bill is all-or-nothing
    for line in input.items:
        if line.product_id:
            p = await db.products.find_one({"id": line.product_id})
            if not p:
                raise HTTPException(status_code=404, detail="product not found")
            if int(p.get("stock", 0)) < line.qty:
                raise HTTPException(status_code=400, detail=f"Only {p.get('stock', 0)} left of {p['name']}")
            line.name, line.price = p["name"], float(p["price"])
            line.cost = float(p.get("cost_price", 0) or 0)
            lines.append((line, p))
        else:
            if not line.service or line.price <= 0:
                raise HTTPException(status_code=422, detail="service lines need a service and price")
            lines.append((line, None))
    amounts = invoice_totals([line for line, _ in lines], tax_pct)
    date = today_iso("Asia/Kolkata")
    bill = Bill(
        id=bill_id,
        idempotency_key=key,
        request_hash=request_hash,
        number=f"HARM-{datetime.now(IST).strftime('%y%m%d')}-{uuid.UUID(bill_id).hex.upper()}",
        items=[l for l, _ in lines],
        **amounts,
        customer_name=input.customer_name.strip(),
        customer_phone=input.customer_phone.strip(),
        payment_mode=input.payment_mode,
        recorded_date=date,
    )
    try:
        saved_bill = await supabase_request(
            "POST",
            "/rest/v1/rpc/harm_create_bill",
            service_role=True,
            json={
                "p_bill": bill.model_dump(mode="json"),
                "p_tax_percent": tax_pct,
            },
        )
    except SupabaseError as exc:
        if key and exc.status_code == 409:
            if saved := await replay():
                return saved
        detail = str(exc)
        if exc.status_code == 400 and detail.startswith("insufficient stock:"):
            raise HTTPException(status_code=400, detail=detail) from exc
        if exc.status_code == 400 and detail == "product not found":
            raise HTTPException(status_code=404, detail=detail) from exc
        logger.exception("Atomic POS bill creation failed")
        raise HTTPException(status_code=502, detail="Bill could not be saved") from exc
    if not isinstance(saved_bill, dict):
        raise HTTPException(status_code=502, detail="Bill could not be saved")
    return Bill(**saved_bill)


@router.get("/bills", response_model=List[Bill])
async def list_bills(owner: dict = Depends(require_owner)):
    docs = await db.bills.find({}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return [Bill(**d) for d in docs]


@router.get("/bills/{id}/pdf")
async def bill_pdf(id: str, owner: dict = Depends(require_owner)):
    from fpdf import FPDF

    doc = await db.bills.find_one({"id": id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="bill not found")
    b = Bill(**doc)
    pdf = FPDF(format=(80, 200))
    pdf.set_margins(5, 5, 5)
    pdf.add_page()
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(0, 6, "H.A.R.M DAILY NEEDS", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 7)
    pdf.multi_cell(0, 3.5, "Bandlaguda Jagir, Hyderabad | +91 8374778183", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.cell(0, 4, f"Bill: {b.number}   Date: {b.recorded_date}", new_x="LMARGIN", new_y="NEXT")
    if b.customer_name:
        pdf.cell(0, 4, f"Customer: {b.customer_name}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 2, "-" * 60, new_x="LMARGIN", new_y="NEXT")
    for it in b.items:
        pdf.cell(44, 4, it.name[:30])
        pdf.cell(8, 4, f"x{it.qty}")
        pdf.cell(0, 4, f"Rs.{money(decimal(it.price) * it.qty):,.2f}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 2, "-" * 60, new_x="LMARGIN", new_y="NEXT")
    if b.tax:
        pdf.cell(0, 4, f"Tax: Rs.{b.tax:,.2f}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 6, f"TOTAL: Rs.{b.total:,.2f}  ({b.payment_mode.upper()})", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "", 7)
    pdf.cell(0, 5, "Thank you! Visit again.", align="C", new_x="LMARGIN", new_y="NEXT")
    return Response(content=bytes(pdf.output()), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{b.number}.pdf"'})


@router.post("/products/bulk")
async def bulk_update(input: BulkUpdate, owner: dict = Depends(require_owner)) -> dict:
    filt = {"id": {"$in": input.ids}}
    if input.delete:
        res = await db.products.delete_many(filt)
        return {"affected": res.deleted_count}
    update: dict = {"$set": {"updated_at": utcnow()}}
    if input.available is not None:
        update["$set"]["available"] = input.available
    if input.category:
        update["$set"]["category"] = input.category
        update["$set"]["subcategory"] = ""
    if input.stock_delta:
        update["$inc"] = {"stock": input.stock_delta}
    res = await db.products.update_many(filt, update)
    if input.stock_delta and input.stock_delta < 0:
        await db.products.update_many({**filt, "stock": {"$lt": 0}}, {"$set": {"stock": 0}})
    return {"affected": res.modified_count}


@router.get("/admin/dashboard-report", response_model=DashboardReport)
async def dashboard_report(
    period: str = "today",
    start_date: Date | None = None,
    end_date: Date | None = None,
    category: str | None = None,
    demo_only: bool = False,
    exclude_demo: bool = False,
    owner: dict = Depends(require_owner),
):
    today = datetime.now(IST).date()
    start, end = _dashboard_dates(period, today, start_date, end_date)
    span = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=span - 1)
    if period in {"this_month", "last_month"}:
        previous_start = previous_end.replace(day=1)
    selected_category = category.strip() if category and category.strip() else None

    # The document adapter fetches a collection before filtering. Read each source
    # once for both periods, concurrently, rather than making eight serial reads.
    bounds = {"$gte": previous_start.isoformat(), "$lte": end.isoformat()}
    scope = {"is_demo": True} if demo_only else {"is_demo": {"$ne": True}} if exclude_demo else {}
    all_transactions, all_bills, all_expenses, products, pending_print_orders = await asyncio.gather(
        db.transactions.find(scope, {"_id": 0}).to_list(None),
        db.bills.find(scope, {"_id": 0}).to_list(None),
        db.expenses.find({"occurred_on": bounds, **scope}, {"_id": 0}).to_list(None),
        db.products.find({}, {"_id": 0}).to_list(50000),
        db.print_orders.count_documents({"status": {"$in": ["received", "printing"]}}),
    )

    def in_period(rows: list[dict], field: str, first: Date, last: Date, limit: int):
        first_iso, last_iso = first.isoformat(), last.isoformat()
        return [row for row in rows if first_iso <= str(row.get(field, "")) <= last_iso][:limit]

    transactions = in_period(all_transactions, "recorded_date", start, end, 50000)
    bills = in_period(all_bills, "recorded_date", start, end, 10000)
    expenses = in_period(all_expenses, "occurred_on", start, end, 50000)
    previous_transactions = in_period(all_transactions, "recorded_date", previous_start, previous_end, 50000)
    previous_bills = in_period(all_bills, "recorded_date", previous_start, previous_end, 10000)
    previous_expenses = in_period(all_expenses, "occurred_on", previous_start, previous_end, 50000)
    collections = collection_summary(all_bills, all_transactions, start.isoformat(), end.isoformat(), min(end, today).isoformat(), selected_category)
    totals = _financial_totals(transactions, bills, selected_category)
    previous = _financial_totals(previous_transactions, previous_bills, selected_category)
    operating_expenses = round(
        _operating_expenses_paise(expenses, selected_category) / 100, 2
    )
    previous_operating_expenses = round(
        _operating_expenses_paise(previous_expenses, selected_category) / 100, 2
    )
    unallocated_expenses = selected_category is not None and sum(int(e.get("amount_paise", 0) or 0) for e in expenses if e.get("status", "posted") == "posted" and not e.get("business_category")) != 0
    previous_unallocated_expenses = selected_category is not None and sum(int(e.get("amount_paise", 0) or 0) for e in previous_expenses if e.get("status", "posted") == "posted" and not e.get("business_category")) != 0
    net_operating_profit = (
        round(totals["gross_profit"] - operating_expenses, 2)
        if totals["gross_profit"] is not None and not unallocated_expenses
        else None
    )
    previous_net_profit = (
        round(previous["gross_profit"] - previous_operating_expenses, 2)
        if previous["gross_profit"] is not None and not previous_unallocated_expenses
        else None
    )

    def percent_change(current: float | None, old: float | None) -> float | None:
        if current is None or old is None or old == 0:
            return None
        return round((current - old) / abs(old) * 100, 2)

    relevant = totals["transactions"]
    daily_totals: dict[str, dict] = {}
    category_totals: dict[str, dict] = {}
    product_totals: dict[str, dict] = {}
    division_totals: dict[str, dict] = {}
    division_names = {
        "stationery": "Stationery",
        "school_supplies": "School Supplies",
        "xerox": "Xerox",
        "gifts": "Gifts",
        "milk": "Milk",
        "daily_needs": "Daily Needs",
        "money_transfer": "Money Transfer Commission",
        "other": "Other / unclassified",
    }
    service_types = {
        "xerox-bw", "xerox-bw-2side", "xerox-color", "print", "scan",
        "lamination", "binding", "photo-print",
    }

    def division_for(row: dict) -> str:
        transaction_type = str(row.get("type", ""))
        row_category = str(row.get("category") or "")
        if transaction_type in service_types:
            return "xerox"
        if transaction_type == "money-transfer":
            return "money_transfer"
        if row_category in {"Gift Shop", "Gifts"}:
            return "gifts"
        if row_category == "Milk & Dairy":
            return "milk"
        if row_category == "Daily Needs":
            return "daily_needs"
        if row_category in {"Note Books", "School Supplies", "Office Supplies"}:
            return "school_supplies"
        if row_category == "Stationery":
            return "stationery"
        return "other"

    for row in relevant:
        recorded_date = str(row.get("recorded_date", ""))
        point = daily_totals.setdefault(
            recorded_date,
            {
                "sales": 0.0, "gross_profit": 0.0, "operating_expenses": 0.0,
                "costs_complete": True, "expenses_complete": True,
            },
        )
        amount = float(row.get("amount", 0) or 0)
        point["sales"] += amount
        cost_known = _cost_is_recorded(row)
        if cost_known:
            point["gross_profit"] += amount - float(row["cost"])
        else:
            point["costs_complete"] = False

        row_category = str(row.get("category") or "Services")
        category_point = category_totals.setdefault(
            row_category,
            {"category": row_category, "sales": 0.0, "profit": 0.0, "costs_complete": True},
        )
        category_point["sales"] += amount
        if cost_known:
            category_point["profit"] += amount - float(row["cost"])
        else:
            category_point["costs_complete"] = False

        division_key = division_for(row)
        division = division_totals.setdefault(
            division_key,
            {
                "division": division_names[division_key],
                "sales": 0.0,
                "profit": 0.0,
                "costs_complete": True,
                "categories": {},
            },
        )
        division["sales"] += amount
        if cost_known:
            division["profit"] += amount - float(row["cost"])
        else:
            division["costs_complete"] = False
        division_category = division["categories"].setdefault(
            row_category, {"category": row_category, "sales": 0.0}
        )
        division_category["sales"] += amount

        if row.get("type") == "sale":
            name = str(row.get("product_name") or "Product")
            product_point = product_totals.setdefault(
                name,
                {"name": name, "quantity": 0.0, "sales": 0.0, "profit": 0.0, "costs_complete": True},
            )
            product_point["quantity"] += int(row.get("quantity", 0) or 0)
            product_point["sales"] += amount
            if cost_known:
                product_point["profit"] += amount - float(row["cost"])
            else:
                product_point["costs_complete"] = False

    for expense in expenses:
        if expense.get("status", "posted") != "posted":
            continue
        if (
            selected_category is not None
            and expense.get("business_category") != selected_category
        ):
            if not expense.get("business_category"):
                day = str(expense.get("occurred_on", ""))
                daily_totals.setdefault(
                    day,
                    {
                        "sales": 0.0, "gross_profit": 0.0,
                        "operating_expenses": 0.0, "costs_complete": True,
                        "expenses_complete": True,
                    },
                )["expenses_complete"] = False
            continue
        occurred_on = str(expense.get("occurred_on", ""))
        expense_category = str(expense.get("business_category") or "")
        if expense_category:
            category_totals.setdefault(expense_category, {"category": expense_category, "sales": 0.0, "profit": 0.0, "costs_complete": True})
        point = daily_totals.setdefault(
            occurred_on,
            {
                "sales": 0.0, "gross_profit": 0.0, "operating_expenses": 0.0,
                "costs_complete": True, "expenses_complete": True,
            },
        )
        point["operating_expenses"] += int(expense.get("amount_paise", 0) or 0) / 100

    daily = []
    for offset in range(span):
        day = start + timedelta(days=offset)
        point = daily_totals.get(
            day.isoformat(),
            {
                "sales": 0.0, "gross_profit": 0.0, "operating_expenses": 0.0,
                "costs_complete": True, "expenses_complete": True,
            },
        )
        day_gross = (
            round(point["gross_profit"], 2) if point["costs_complete"] else None
        )
        daily.append(
            {
                "date": day.isoformat(),
                "sales": round(point["sales"], 2),
                "gross_profit": day_gross,
                "operating_expenses": round(point["operating_expenses"], 2),
                "profit": (
                    round(point["gross_profit"] - point["operating_expenses"], 2)
                    if point["costs_complete"] and point["expenses_complete"]
                    else None
                ),
            }
        )

    inventory_missing_cost_count = sum(
        1
        for product in products
        if int(product.get("stock", 0) or 0) > 0
        and not _cost_is_recorded({"cost": product.get("cost_price")})
    )
    known_inventory_value = sum(
        float(product["cost_price"]) * max(0, int(product.get("stock", 0) or 0))
        for product in products
        if _cost_is_recorded({"cost": product.get("cost_price")})
    )
    inventory_value = (
        round(known_inventory_value, 2)
        if inventory_missing_cost_count == 0
        else None
    )
    expiry_limit = (today + timedelta(days=7)).isoformat()
    expired_count = sum(
        1
        for product in products
        if product.get("expiry_date") and product["expiry_date"] < today.isoformat()
    )
    expiring_count = sum(
        1
        for product in products
        if product.get("expiry_date")
        and today.isoformat() <= product["expiry_date"] <= expiry_limit
    )

    revenue = totals["revenue_ex_tax"]
    gross_profit = totals["gross_profit"]
    unavailable_metrics = [
        "Credit sales and customer balances",
        "Supplier balances and payments",
        "Bank balance",
        "Milk wastage and returns",
        "Branch performance",
        "Inventory aging",
        "Finalized accounting profit",
        "Historical operating expenses before this feature was enabled",
    ]
    if totals["missing_cost_count"]:
        unavailable_metrics.append(
            f"Direct costs for {totals['missing_cost_count']} transaction(s)"
        )
    if unallocated_expenses:
        unavailable_metrics.append("Unallocated expenses for the selected category")
    if inventory_missing_cost_count:
        unavailable_metrics.append(
            f"Cost basis missing for {inventory_missing_cost_count} stocked product(s)"
        )
    if selected_category is not None:
        unavailable_metrics.append(
            "Returns, refunds, and milk wastage"
        )

    hourly_sales: list[dict] = []
    if span == 1 and relevant:
        hourly = [0.0] * 24
        timestamp_count = 0
        for row in relevant:
            created_at = _parse_activity_datetime(row.get("created_at"))
            if not created_at:
                continue
            hour = created_at.astimezone(IST).hour
            hourly[hour] += float(row.get("amount", 0) or 0)
            timestamp_count += 1
        if timestamp_count:
            hourly_sales = [
                {"hour": f"{hour:02d}:00", "sales": round(amount, 2)}
                for hour, amount in enumerate(hourly)
            ]

    for division in division_totals.values():
        division["profit"] = (
            round(division["profit"], 2) if division["costs_complete"] else None
        )
        division["categories"] = sorted(
            division["categories"].values(), key=lambda row: row["sales"], reverse=True
        )
    categories = [
        {
            "category": row["category"],
            "sales": round(row["sales"], 2),
            "profit": round(row["profit"], 2) if row["costs_complete"] else None,
        }
        for row in category_totals.values()
    ]
    # Expenses are assigned by their recorded business category. Shared expenses
    # are not silently spread across categories using an invented allocation.
    unallocated_amount = round(sum(int(e.get("amount_paise", 0) or 0) for e in expenses
        if e.get("status", "posted") == "posted" and not e.get("business_category")) / 100, 2)
    for item in categories:
        item["allocated_expenses"] = round(_operating_expenses_paise(expenses, item["category"]) / 100, 2)
        item["net_operating_profit"] = round(item["profit"] - item["allocated_expenses"], 2) if item["profit"] is not None and unallocated_amount == 0 else None
        item["margin_pct"] = round(item["net_operating_profit"] / item["sales"] * 100, 2) if item["net_operating_profit"] is not None and item["sales"] else None
    top_products = [
        {
            "name": row["name"],
            "quantity": int(row["quantity"]),
            "sales": round(row["sales"], 2),
            "profit": round(row["profit"], 2) if row["costs_complete"] else None,
        }
        for row in product_totals.values()
    ]
    return DashboardReport(
        contains_demo_data=any(row.get("is_demo") for row in [*transactions, *bills, *expenses]),
        period=period,
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        previous_start_date=previous_start.isoformat(),
        previous_end_date=previous_end.isoformat(),
        category=selected_category,
        revenue_ex_tax=revenue,
        revenue_incl_tax=totals["revenue_incl_tax"],
        gross_profit=gross_profit,
        cogs=totals["cogs"],
        margin_pct=(
            round(net_operating_profit / revenue * 100, 2)
            if net_operating_profit is not None and revenue
            else None
        ),
        gross_margin_pct=(
            round(gross_profit / revenue * 100, 2)
            if gross_profit is not None and revenue
            else None
        ),
        operating_expenses=operating_expenses,
        unallocated_expenses=unallocated_amount,
        net_operating_profit=net_operating_profit,
        transaction_count=len(relevant),
        tax_collected=totals["tax_collected"],
        **collections,
        inventory_value=inventory_value,
        inventory_item_count=len(products),
        costs_complete=totals["costs_complete"],
        missing_cost_count=totals["missing_cost_count"],
        inventory_value_complete=inventory_missing_cost_count == 0,
        inventory_missing_cost_count=inventory_missing_cost_count,
        low_stock_count=sum(
            1
            for product in products
            if 0 < int(product.get("stock", 0) or 0)
            <= int(product.get("reorder_level", 5) or 5)
        ),
        out_of_stock_count=sum(
            1 for product in products if int(product.get("stock", 0) or 0) <= 0
        ),
        expired_count=expired_count,
        expiring_count=expiring_count,
        pending_print_orders=pending_print_orders,
        previous_revenue_ex_tax=previous["revenue_ex_tax"],
        previous_gross_profit=previous["gross_profit"],
        previous_operating_expenses=previous_operating_expenses,
        previous_net_operating_profit=previous_net_profit,
        revenue_change_pct=percent_change(revenue, previous["revenue_ex_tax"]),
        profit_change_pct=percent_change(gross_profit, previous["gross_profit"]),
        net_profit_change_pct=percent_change(
            net_operating_profit, previous_net_profit
        ),
        expense_change_pct=percent_change(
            operating_expenses, previous_operating_expenses
        ),
        daily=daily,
        hourly_sales=hourly_sales,
        categories=sorted(categories, key=lambda row: row["sales"], reverse=True),
        category_profitability=category_profitability(relevant, expenses, division_for, selected_category),
        business_divisions=sorted(
            division_totals.values(), key=lambda row: row["sales"], reverse=True
        ),
        available_categories=sorted(
            {
                str(row.get("category") or "Services")
                for row in transactions
                if row.get("category") or row.get("type") != "sale"
            }
        ),
        top_products=sorted(
            top_products,
            key=lambda row: row["profit"] if row["profit"] is not None else -math.inf,
            reverse=True,
        )[:10],
        top_selling=sorted(
            top_products, key=lambda row: row["quantity"], reverse=True
        )[:10],
        unavailable_metrics=unavailable_metrics,
    )


@router.get("/admin/overview", response_model=Overview)
async def overview(owner: dict = Depends(require_owner)):
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    month = today[:7]
    since = (now - timedelta(days=185)).strftime("%Y-%m-%d")
    txns = await db.transactions.find({"recorded_date": {"$gte": since}}, {"_id": 0}).to_list(20000)
    products = await db.products.find({}, {"_id": 0}).to_list(2000)

    t_today = [t for t in txns if t["recorded_date"] == today]
    t_month = [t for t in txns if t["recorded_date"].startswith(month)]
    profit = lambda rows: _sum(rows, "amount") - _sum(rows, "cost")  # noqa: E731
    mt = lambda rows: [t for t in rows if t["type"] == "money-transfer"]  # noqa: E731

    daily = []
    for off in range(29, -1, -1):
        d = (now - timedelta(days=off)).strftime("%Y-%m-%d")
        rows = [t for t in txns if t["recorded_date"] == d]
        daily.append({"date": d, "revenue": _sum(rows, "amount"), "profit": profit(rows)})
    monthly = []
    for off in range(5, -1, -1):
        m = _month_at_offset(now, off)
        rows = [t for t in txns if t["recorded_date"].startswith(m)]
        if not any(x["month"] == m for x in monthly):
            monthly.append({"month": m, "revenue": _sum(rows, "amount"), "profit": profit(rows)})

    cats: dict[str, dict] = {}
    tops: dict[str, dict] = {}
    for t in t_month:
        if t["type"] == "sale":
            c = cats.setdefault(t.get("category") or "Other", {"category": t.get("category") or "Other", "revenue": 0.0, "qty": 0})
            c["revenue"] += t["amount"]; c["qty"] += t["quantity"]
            p = tops.setdefault(t.get("product_name") or "?", {"name": t.get("product_name") or "?", "revenue": 0.0, "qty": 0})
            p["revenue"] += t["amount"]; p["qty"] += t["quantity"]

    low = [p for p in products if 0 < p.get("stock", 0) <= p.get("reorder_level", 5)]
    out = [p for p in products if p.get("stock", 0) <= 0]
    notices: list[Notice] = [Notice(kind="out-of-stock", title=p["name"], detail="Out of stock") for p in out[:10]]
    notices += [Notice(kind="low-stock", title=p["name"], detail=f"Only {p['stock']} remaining") for p in sorted(low, key=lambda x: x["stock"])[:10]]
    soon = (now + timedelta(days=2)).strftime("%Y-%m-%d")
    notices += [Notice(kind="expiry", title=p["name"], detail=f"Expires {p['expiry_date']}") for p in products if p.get("expiry_date") and p["expiry_date"] <= soon]
    async for pc in db.price_changes.find().sort("created_at", -1).limit(5):
        notices.append(Notice(kind="price-change", title=pc["name"], detail=f"Price Rs.{pc['old']} -> Rs.{pc['new']}"))
    async for r in db.reviews.find({"created_at": {"$gte": utcnow() - timedelta(days=3)}}).sort("created_at", -1).limit(5):
        notices.append(Notice(kind="review", title=f"New {r['rating']}-star review", detail=f"{r['name']}: {r['comment'][:60]}"))
    notices.append(Notice(kind="summary", title="Today's summary", detail=f"Rs.{_sum(t_today, 'amount'):,.0f} sales, Rs.{profit(t_today):,.0f} profit, {len(t_today)} entries"))

    bills_today = await db.bills.count_documents({"recorded_date": today})
    walkins = len([t for t in t_today if not t.get("bill_id")])

    # ---- business units: School & Office vs Dairy & Beverages vs Xerox vs Money Transfer
    pmap = {p["id"]: p for p in products}

    def unit_of(t: dict) -> str:
        if t["type"] in ("xerox-bw", "xerox-bw-2side", "xerox-color", "print", "scan", "lamination", "binding", "photo-print"):
            return "xerox"
        if t["type"] == "money-transfer":
            return "money"
        p = pmap.get(t.get("product_id", ""), {})
        cat = t.get("category") or p.get("category", "")
        if cat == "Gift Shop":
            return "gifts"
        if cat == "Milk & Dairy" or (cat == "Daily Needs" and p.get("subcategory") in BEVERAGE_SUBS):
            return "dairy"
        return "school" if cat in SCHOOL_CATS else "other"

    def prod_unit(p: dict) -> str:
        if p.get("category") == "Gift Shop":
            return "gifts"
        if p.get("category") == "Milk & Dairy" or (p.get("category") == "Daily Needs" and p.get("subcategory") in BEVERAGE_SUBS):
            return "dairy"
        return "school" if p.get("category") in SCHOOL_CATS else "other"

    units = []
    for uid, label in UNITS:
        td = [t for t in t_today if unit_of(t) == uid]
        mo = [t for t in t_month if unit_of(t) == uid]
        units.append({"id": uid, "label": label, "today": _sum(td, "amount"), "month": _sum(mo, "amount"),
                      "today_profit": profit(td), "month_profit": profit(mo),
                      "sold_today": int(sum(t["quantity"] for t in td if t["type"] == "sale")),
                      "products": len([p for p in products if prod_unit(p) == uid])})
    snapshot = []
    for uid, label in (("school", "School & Office Supplies"), ("dairy", "Milk, Dairy & Beverages"), ("gifts", "Gift Items"), ("other", "Daily Needs")):
        ps = [p for p in products if prod_unit(p) == uid]
        snapshot.append({"label": label, "items": int(sum(max(p.get("stock", 0), 0) for p in ps)),
                         "value": float(sum(float(p.get("cost_price") or 0) * max(p.get("stock", 0), 0) for p in ps))})
    gift_categories: dict[str, dict] = {}
    for t in t_month:
        if t["type"] != "sale":
            continue
        p = pmap.get(t.get("product_id", ""), {})
        if (t.get("category") or p.get("category", "")) != "Gift Shop":
            continue
        subcategory = p.get("subcategory") or "Other Gift Items"
        row = gift_categories.setdefault(
            subcategory,
            {"category": subcategory, "revenue": 0.0, "profit": 0.0, "qty": 0},
        )
        row["revenue"] += float(t.get("amount", 0) or 0)
        row["profit"] += float(t.get("amount", 0) or 0) - float(t.get("cost", 0) or 0)
        row["qty"] += int(t.get("quantity", 0) or 0)
    payments = {"cash": 0.0, "upi": 0.0, "card": 0.0}
    async for b in db.bills.find({"recorded_date": today}):
        payments[b.get("payment_mode", "cash")] = payments.get(b.get("payment_mode", "cash"), 0) + float(b.get("total", 0))
    payments["cash"] += _sum([t for t in t_today if not t.get("bill_id")], "amount")
    activity = []
    for t in sorted(
        t_today,
        key=lambda row: _parse_activity_datetime(row.get("created_at")) or utcnow(),
        reverse=True,
    )[:15]:
        created_at = _parse_activity_datetime(t.get("created_at"))
        tm = created_at.astimezone(IST).strftime("%I:%M %p") if created_at else ""
        label = t.get("product_name") or {"money-transfer": "Money Transfer Commission"}.get(t["type"], t["type"].replace("-", " ").title())
        activity.append({"time": tm, "label": label, "amount": float(t["amount"])})
    ranked = sorted(tops.values(), key=lambda p: -p["revenue"])
    sold_ids = {t.get("product_id") for t in t_month if t["type"] == "sale"}
    unsold = [p["name"] for p in products if p["id"] not in sold_ids and p.get("available", True)]
    return Overview(
        today_sales=_sum(t_today, "amount"),
        today_profit=profit(t_today),
        month_revenue=_sum(t_month, "amount"),
        month_profit=profit(t_month),
        total_products=len(products),
        inventory_value=float(sum(float(p.get("cost_price") or p.get("price", 0)) * max(p.get("stock", 0), 0) for p in products)),
        products_sold_today=int(sum(t["quantity"] for t in t_today if t["type"] == "sale")),
        customers_served=bills_today + walkins,
        low_stock_count=len(low),
        out_of_stock_count=len(out),
        today_commission=_sum(mt(t_today), "amount"),
        month_commission=_sum(mt(t_month), "amount"),
        transfer_count=len(mt(txns)),
        daily=daily,
        monthly=monthly,
        categories=sorted(cats.values(), key=lambda c: -c["revenue"]),
        gift_categories=sorted(gift_categories.values(), key=lambda c: -c["revenue"])[:8],
        top_products=ranked[:8],
        notices=notices,
        bills_today=bills_today,
        units=units,
        payments=payments,
        activity=activity,
        snapshot=snapshot,
        best_product=ranked[0]["name"] if ranked else "",
        worst_product=(unsold[0] + " (no sales)") if unsold else (ranked[-1]["name"] if ranked else ""),
    )


@router.post("/purchases", response_model=Purchase, status_code=201)
async def create_purchase(input: PurchaseCreate, owner: dict = Depends(require_owner)):
    p = await db.products.find_one({"id": input.product_id})
    if not p:
        raise HTTPException(status_code=404, detail="product not found")
    cost_total = money(input.cost_total)
    unit_cost, average_cost = purchase_costs(p.get("stock", 0), p.get("cost_price", 0) or 0, input.qty, cost_total)
    await db.products.update_one({"id": p["id"]}, {"$inc": {"stock": input.qty}, "$set": {"cost_price": average_cost, "updated_at": utcnow()}})
    obj = Purchase(product_id=p["id"], product_name=p["name"], qty=input.qty, cost_total=cost_total,
                   unit_cost=unit_cost, vendor=input.vendor.strip(), payment_method=input.payment_method, recorded_date=today_iso("Asia/Kolkata"))
    await db.purchases.insert_one(obj.model_dump())
    return obj


@router.get("/purchases", response_model=List[Purchase])
async def list_purchases(owner: dict = Depends(require_owner)):
    return [Purchase(**d) for d in await db.purchases.find({}, {"_id": 0}).sort("created_at", -1).to_list(200)]
