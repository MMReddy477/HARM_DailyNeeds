"""Owner-only finance, ledger, close, alert, and recommendation workflows."""

import asyncio
import csv
import hmac
import io
import logging
import math
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from openpyxl import Workbook

from lib.db import db
from lib.money import decimal, money
from lib.collections import collection_summary, is_customer_receipt
from lib.supabase_client import SupabaseError
from models.admin_finance import (
    AlertReconcileResult,
    ClosingReopenRequest,
    DailyClose,
    DailyCloseRequest,
    ExpenseCreate,
    ExpenseRecord,
    ExpenseReversalRequest,
    InventoryAlert,
    LedgerEntry,
    LedgerPage,
    Recommendation,
    RecommendationReport,
)
from models.catalog import utcnow
from routers.auth import require_owner

router = APIRouter(tags=["admin-finance"])
logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")
MAX_LEDGER_PAGE_SIZE = 200
MAX_DOCUMENTS = 50_000


def _paise(amount: Decimal) -> int:
    return int(amount * 100)


def _money(paise: int) -> float:
    return round(paise / 100, 2)


def _datetime(value: datetime | str | None) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return utcnow()


def _expense_from_doc(doc: dict) -> ExpenseRecord:
    amount_paise = int(doc.get("amount_paise", 0) or 0)
    return ExpenseRecord(
        id=str(doc.get("id", "")),
        amount=_money(amount_paise),
        amount_paise=amount_paise,
        category=str(doc.get("category", "")),
        business_category=str(doc.get("business_category", "")),
        payment_method=str(doc.get("payment_method", "unknown")),
        occurred_on=str(doc.get("occurred_on", "")),
        vendor=str(doc.get("vendor", "")),
        reference=str(doc.get("reference", "")),
        note=str(doc.get("note", "")),
        entry_type=doc.get("entry_type", "expense"),
        status=str(doc.get("status", "posted")),
        original_expense_id=str(doc.get("original_expense_id", "")),
        reversal_reason=str(doc.get("reversal_reason", "")),
        created_by=str(doc.get("created_by", "")),
        created_at=_datetime(doc.get("created_at")),
    )


async def _all(collection: str, query: dict | None = None) -> list[dict]:
    return await getattr(db, collection).find(query or {}, {"_id": 0}).to_list(
        MAX_DOCUMENTS
    )


async def _ledger_items(
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    search: str | None = None,
    demo_only: bool = False,
    exclude_demo: bool = False,
) -> list[LedgerEntry]:
    scope = {"is_demo": True} if demo_only else {"is_demo": {"$ne": True}} if exclude_demo else None
    transactions, bills, purchases, expenses = await asyncio.gather(
        _all("transactions", scope),
        _all("bills", scope),
        _all("purchases", scope),
        _all("expenses", scope),
    )
    reversal_ids = {
        str(row.get("original_expense_id"))
        for row in expenses
        if row.get("entry_type") == "expense_reversal"
    }
    entries: list[LedgerEntry] = []
    bill_categories: dict[str, set[str]] = {}
    for transaction in transactions:
        if transaction.get("bill_id") and not is_customer_receipt(transaction):
            bill_categories.setdefault(str(transaction["bill_id"]), set()).add(str(transaction.get("category") or "Services"))

    for bill in bills:
        bill_id = str(bill.get("id", ""))
        entries.append(
            LedgerEntry(
                id=bill_id,
                occurred_on=str(bill.get("recorded_date", "")),
                created_at=_datetime(bill.get("created_at")),
                transaction_type="retail_sale",
                reference=str(bill.get("number", bill_id)),
                description=f"POS bill · {len(bill.get('items') or [])} line(s)",
                customer=str(bill.get("customer_name", "")),
                amount=float(bill.get("total", 0) or 0),
                payment_method=str(bill.get("payment_mode", "unknown")),
                source="bill",
                details={
                    "subtotal": float(bill.get("subtotal", 0) or 0),
                    "tax": float(bill.get("tax", 0) or 0),
                    "items": bill.get("items") or [],
                    "categories": sorted(bill_categories.get(bill_id, set())),
                },
            )
        )

    for row in transactions:
        if row.get("bill_id") and not is_customer_receipt(row):
            continue
        transaction_type_value = str(row.get("type", "transaction"))
        entries.append(
            LedgerEntry(
                id=str(row.get("id", "")),
                occurred_on=str(row.get("recorded_date", "")),
                created_at=_datetime(row.get("created_at")),
                transaction_type=transaction_type_value,
                reference=str(row.get("bill_id", "")),
                description=str(row.get("description", "")),
                customer=str(row.get("customer_name", "")),
                amount=float(row.get("amount", 0) or 0),
                payment_method=str(row.get("payment_method", "unknown")),
                source="transaction",
                details={
                    "product_id": row.get("product_id", ""),
                    "category": row.get("category", "Services"),
                    "product_name": row.get("product_name", ""),
                    "quantity": row.get("quantity", 0),
                    "cost": row.get("cost", 0),
                },
            )
        )

    for row in purchases:
        amount = float(row.get("cost_total", 0) or 0)
        entries.append(
            LedgerEntry(
                id=str(row.get("id", "")),
                occurred_on=str(row.get("recorded_date", "")),
                created_at=_datetime(row.get("created_at")),
                transaction_type="inventory_purchase",
                reference=str(row.get("id", "")),
                description=f"Stock purchase · {row.get('product_name', '')}",
                supplier=str(row.get("vendor", "")),
                amount=-abs(amount),
                payment_method=str(row.get("payment_method", "unknown")),
                source="purchase",
                details={
                    "product_id": row.get("product_id", ""),
                    "quantity": row.get("qty", 0),
                    "unit_cost": row.get("unit_cost", 0),
                    "profit_treatment": "inventory purchase; excluded from operating expenses",
                },
            )
        )

    for row in expenses:
        is_reversal = row.get("entry_type") == "expense_reversal"
        amount = _money(int(row.get("amount_paise", 0) or 0))
        original_id = str(row.get("original_expense_id", ""))
        entries.append(
            LedgerEntry(
                id=str(row.get("id", "")),
                occurred_on=str(row.get("occurred_on", "")),
                created_at=_datetime(row.get("created_at")),
                transaction_type="expense_reversal" if is_reversal else "operating_expense",
                reference=original_id or str(row.get("reference", "")),
                description=(
                    f"Expense reversal · {row.get('reversal_reason', '')}"
                    if is_reversal
                    else str(row.get("note") or row.get("category", "Expense"))
                ),
                supplier=str(row.get("vendor", "")),
                amount=-amount,
                payment_method=str(row.get("payment_method", "unknown")),
                status="reversal" if is_reversal else (
                    "reversed" if str(row.get("id", "")) in reversal_ids else "posted"
                ),
                source="expense",
                details={
                    "category": row.get("category", ""),
                    "business_category": row.get("business_category", ""),
                    "created_by": row.get("created_by", ""),
                    "reason": row.get("reversal_reason", ""),
                },
            )
        )

    if start_date:
        entries = [entry for entry in entries if entry.occurred_on >= start_date.isoformat()]
    if end_date:
        entries = [entry for entry in entries if entry.occurred_on <= end_date.isoformat()]
    if transaction_type and transaction_type != "all":
        entries = [entry for entry in entries if entry.transaction_type == transaction_type]
    normalized_search = (search or "").strip().lower()
    if normalized_search:
        entries = [
            entry
            for entry in entries
            if normalized_search
            in " ".join(
                [
                    entry.id,
                    entry.reference,
                    entry.description,
                    entry.customer,
                    entry.supplier,
                    entry.transaction_type,
                ]
            ).lower()
        ]
    return sorted(entries, key=lambda entry: entry.created_at, reverse=True)


@router.post("/admin/expenses", response_model=ExpenseRecord, status_code=201)
async def create_expense(
    input: ExpenseCreate, owner: dict = Depends(require_owner)
) -> ExpenseRecord:
    amount_paise = _paise(input.amount)
    doc = {
        "id": str(uuid.uuid4()),
        "amount_paise": amount_paise,
        "category": input.category,
        "business_category": input.business_category,
        "payment_method": input.payment_method,
        "occurred_on": input.occurred_on.isoformat(),
        "vendor": input.vendor,
        "reference": input.reference,
        "note": input.note,
        "entry_type": "expense",
        "status": "posted",
        "created_by": str(owner["id"]),
        "created_at": utcnow(),
    }
    await db.expenses.insert_one(doc)
    return _expense_from_doc(doc)


@router.get("/admin/expenses", response_model=list[ExpenseRecord])
async def list_expenses(
    start_date: date | None = None,
    end_date: date | None = None,
    owner: dict = Depends(require_owner),
) -> list[ExpenseRecord]:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    query: dict = {}
    if start_date or end_date:
        bounds: dict[str, str] = {}
        if start_date:
            bounds["$gte"] = start_date.isoformat()
        if end_date:
            bounds["$lte"] = end_date.isoformat()
        query["occurred_on"] = bounds
    docs = await db.expenses.find(query, {"_id": 0}).sort("created_at", -1).to_list(5000)
    reversal_docs = (
        docs
        if not query
        else await db.expenses.find(
            {"entry_type": "expense_reversal"}, {"_id": 0}
        ).to_list(5000)
    )
    reversals = {
        str(doc.get("original_expense_id", ""))
        for doc in reversal_docs
        if doc.get("entry_type") == "expense_reversal"
    }
    return [
        _expense_from_doc(
            {
                **doc,
                "status": (
                    "reversed"
                    if doc.get("entry_type") == "expense"
                    and str(doc.get("id", "")) in reversals
                    else doc.get("status", "posted")
                ),
            }
        )
        for doc in docs
    ]


@router.post(
    "/admin/expenses/{expense_id}/reverse",
    response_model=ExpenseRecord,
    status_code=201,
)
async def reverse_expense(
    expense_id: str,
    input: ExpenseReversalRequest,
    owner: dict = Depends(require_owner),
) -> ExpenseRecord:
    original = await db.expenses.find_one(
        {"id": expense_id, "entry_type": "expense"}, {"_id": 0}
    )
    if not original:
        raise HTTPException(status_code=404, detail="expense not found")
    reversal_id = f"reversal:{expense_id}"
    if await db.expenses.find_one({"id": reversal_id}, {"_id": 0}):
        raise HTTPException(status_code=409, detail="expense already has a reversal")

    reversal = {
        "id": reversal_id,
        "amount_paise": -abs(int(original.get("amount_paise", 0) or 0)),
        "category": str(original.get("category", "")),
        "business_category": str(original.get("business_category", "")),
        "payment_method": str(original.get("payment_method", "unknown")),
        "occurred_on": datetime.now(IST).date().isoformat(),
        "vendor": str(original.get("vendor", "")),
        "reference": str(original.get("reference", "")),
        "note": f"Reversal of {expense_id}",
        "entry_type": "expense_reversal",
        "status": "posted",
        "original_expense_id": expense_id,
        "reversal_reason": input.reason,
        "created_by": str(owner["id"]),
        "created_at": utcnow(),
    }
    try:
        await db.expenses.insert_one(reversal)
    except SupabaseError as exc:
        if exc.status_code == 409:
            raise HTTPException(status_code=409, detail="expense already has a reversal") from exc
        raise
    return _expense_from_doc(reversal)


@router.get("/admin/ledger", response_model=LedgerPage)
async def transaction_ledger(
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=MAX_LEDGER_PAGE_SIZE),
    demo_only: bool = False,
    exclude_demo: bool = False,
    category: str | None = Query(default=None, max_length=120),
    owner: dict = Depends(require_owner),
) -> LedgerPage:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    items = await _ledger_items(
        start_date=start_date,
        end_date=end_date,
        transaction_type=transaction_type,
        search=q,
        demo_only=demo_only,
        exclude_demo=exclude_demo,
    )
    if category:
        # Show matching documents; mixed-category POS bills retain their full bill amount.
        items = [entry for entry in items if category in entry.details.get("categories", [])
                 or (entry.details.get("business_category") or entry.details.get("category")) == category]
    first = (page - 1) * page_size
    return LedgerPage(items=items[first : first + page_size], total=len(items), page=page, page_size=page_size)


@router.get("/admin/ledger/export.csv")
async def export_transaction_ledger(
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    q: str | None = Query(default=None, max_length=120),
    owner: dict = Depends(require_owner),
) -> Response:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    entries = await _ledger_items(
        start_date=start_date,
        end_date=end_date,
        transaction_type=transaction_type,
        search=q,
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Date",
            "Type",
            "Reference",
            "Description",
            "Customer",
            "Supplier",
            "Amount INR",
            "Payment Method",
            "Status",
            "Financial",
        ]
    )
    for entry in entries:
        text_fields = [
            entry.id,
            entry.occurred_on,
            entry.transaction_type,
            entry.reference,
            entry.description,
            entry.customer,
            entry.supplier,
        ]
        safe_fields = [
            f"'{value}" if value.startswith(("=", "+", "-", "@")) else value
            for value in text_fields
        ]
        writer.writerow(
            safe_fields
            + [
                f"{entry.amount:.2f}",
                entry.payment_method,
                entry.status,
                entry.financial,
            ]
        )
    filename = f"harm-ledger-{datetime.now(IST).date().isoformat()}.csv"
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/ledger/export.xlsx")
async def export_transaction_ledger_xlsx(
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    q: str | None = Query(default=None, max_length=120),
    owner: dict = Depends(require_owner),
) -> Response:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    entries = await _ledger_items(
        start_date=start_date,
        end_date=end_date,
        transaction_type=transaction_type,
        search=q,
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Transaction Ledger"
    sheet.append(
        [
            "ID",
            "Date",
            "Type",
            "Reference",
            "Description",
            "Customer",
            "Supplier",
            "Amount INR",
            "Payment Method",
            "Status",
            "Financial",
        ]
    )
    for entry in entries:
        text_fields = [
            entry.id,
            entry.occurred_on,
            entry.transaction_type,
            entry.reference,
            entry.description,
            entry.customer,
            entry.supplier,
        ]
        safe_fields = [
            f"'{value}" if value.startswith(("=", "+", "-", "@")) else value
            for value in text_fields
        ]
        sheet.append(
            safe_fields
            + [
                entry.amount,
                entry.payment_method,
                entry.status,
                entry.financial,
            ]
        )
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    output = io.BytesIO()
    workbook.save(output)
    filename = f"harm-ledger-{datetime.now(IST).date().isoformat()}.xlsx"
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def _daily_close_snapshot(
    close_date: date, opening_cash: float | None = None
) -> dict:
    day = close_date.isoformat()
    all_bills, all_transactions, expenses, purchases, closing = await asyncio.gather(
        _all("bills", {"is_demo": {"$ne": True}}),
        _all("transactions", {"is_demo": {"$ne": True}}),
        _all("expenses", {"occurred_on": day, "is_demo": {"$ne": True}}),
        _all("purchases", {"recorded_date": day, "is_demo": {"$ne": True}}),
        db.closings.find_one({"id": day}, {"_id": 0}),
    )
    bills = [row for row in all_bills if row.get("recorded_date") == day]
    transactions = [row for row in all_transactions if row.get("recorded_date") == day]
    collections = collection_summary(all_bills, all_transactions, day, day, day)
    manual_transactions = [
        row
        for row in transactions
        if not row.get("bill_id") and float(row.get("amount", 0) or 0) != 0
    ]
    unknown_sales_payment_count = sum(
        1
        for row in manual_transactions
        if str(row.get("payment_method", "")).lower()
        not in {"cash", "upi", "card", "bank", "credit"}
    )
    unknown_sales_payment_count += sum(
        1
        for bill in bills
        if str(bill.get("payment_mode", "")).lower()
        not in {"cash", "upi", "card", "bank", "credit"}
    )
    unknown_expense_payment_count = sum(
        1
        for row in expenses
        if row.get("status", "posted") == "posted"
        and int(row.get("amount_paise", 0) or 0) != 0
        and str(row.get("payment_method", "")).lower()
        not in {"cash", "upi", "card", "bank"}
    )
    unknown_purchase_payment_count = sum(1 for row in purchases if str(row.get("payment_method", "unknown")).lower() not in {"cash", "upi", "card", "bank", "credit"})
    unknown_payment_count = unknown_sales_payment_count + unknown_expense_payment_count + unknown_purchase_payment_count
    cash_sales_complete = unknown_sales_payment_count == 0 and collections["collections_complete"]
    stored_opening_value = (closing or {}).get("opening_cash", opening_cash)
    stored_opening = (
        float(stored_opening_value) if stored_opening_value is not None else None
    )
    expected_cash_available = (
        unknown_payment_count == 0 and stored_opening is not None and collections["collections_complete"]
    )
    recorded_cash_sales = decimal(collections["payments"]["cash"])
    cash_expenses_paise = sum(
        int(row.get("amount_paise", 0) or 0)
        for row in expenses
        if str(row.get("payment_method", "")).lower() == "cash"
        and row.get("status", "posted") == "posted"
    )
    operating_expenses_paise = sum(
        int(row.get("amount_paise", 0) or 0)
        for row in expenses
        if row.get("status", "posted") == "posted"
    )
    from routers.admin_ops import _financial_totals
    financial = _financial_totals(transactions, bills, None)
    revenue, gross_profit, missing_cost_count = financial["revenue_ex_tax"], financial["gross_profit"], financial["missing_cost_count"]
    operating_expenses = _money(operating_expenses_paise)
    cash_sales = money(recorded_cash_sales) if cash_sales_complete else None
    cash_purchases = sum((decimal(row.get("cost_total", 0) or 0) for row in purchases if str(row.get("payment_method", "unknown")).lower() == "cash"), decimal(0))
    expected_cash = (
        money(decimal(stored_opening) + recorded_cash_sales - decimal(_money(cash_expenses_paise)) - cash_purchases)
        if expected_cash_available and stored_opening is not None
        else None
    )
    actual = (closing or {}).get("actual_counted_cash")
    status = str((closing or {}).get("status", "open"))
    if (
        status == "closed"
        and actual is not None
        and (closing or {}).get("expected_cash_available") is True
        and (closing or {}).get("expected_closing_cash") is not None
    ):
        stored_expected = float((closing or {})["expected_closing_cash"])
        cash_difference = round(float(actual) - stored_expected, 2)
    else:
        cash_difference = None
    return {
        "date": day,
        "status": status,
        "opening_cash": stored_opening,
        "opening_cash_recorded": stored_opening is not None,
        "cash_sales": cash_sales,
        "cash_sales_complete": cash_sales_complete,
        "expected_cash_available": expected_cash_available,
        "unknown_payment_count": unknown_payment_count,
        "cash_expenses": _money(cash_expenses_paise),
        "cash_purchases": money(cash_purchases),
        "upi_collections": collections["payments"]["upi"] if collections["collections_complete"] else None,
        "expected_closing_cash": expected_cash,
        "actual_counted_cash": float(actual) if actual is not None else None,
        "cash_difference": cash_difference,
        "total_sales": round(revenue, 2),
        "gross_profit": gross_profit,
        "operating_expenses": operating_expenses,
        "net_operating_profit": (
            round(gross_profit - operating_expenses, 2)
            if gross_profit is not None
            else None
        ),
        "approved_by": str((closing or {}).get("approved_by", "")),
        "approved_at": (closing or {}).get("approved_at"),
        "audit_history": (closing or {}).get("audit_history", []),
        "limitations": [
            *(
                ["Cash sales are unavailable because payment methods are missing for one or more bills or transactions."]
                if not cash_sales_complete
                else []
            ),
            *(
                ["Opening cash is unavailable; enter the counted opening balance to calculate expected cash."]
                if stored_opening is None
                else []
            ),
            *(
                ["Expected cash and cash variance are unavailable because payment methods are missing for one or more entries."]
                if unknown_payment_count
                else []
            ),
            "Supplier payments, customer collections, refunds, owner cash movements, and bank settlements are not represented in the current data model.",
            "Cash closing is an operational estimate; it is not finalized accounting.",
            *(
                [f"Profit is unavailable because direct costs are missing for {missing_cost_count} transaction(s)."]
                if missing_cost_count
                else []
            ),
        ],
    }


@router.get("/admin/closing", response_model=DailyClose)
async def daily_close_preview(
    close_date: date = Query(alias="date"),
    opening_cash: Decimal | None = Query(
        default=None, ge=0, max_digits=12, decimal_places=2
    ),
    owner: dict = Depends(require_owner),
) -> DailyClose:
    if close_date > datetime.now(IST).date():
        raise HTTPException(status_code=422, detail="close date cannot be in the future")
    return DailyClose(
        **await _daily_close_snapshot(
            close_date, float(opening_cash) if opening_cash is not None else None
        )
    )


@router.get("/admin/closings", response_model=list[DailyClose])
async def list_daily_closings(
    limit: int = Query(default=30, ge=1, le=100),
    owner: dict = Depends(require_owner),
) -> list[DailyClose]:
    docs = await db.closings.find({}, {"_id": 0}).sort("date", -1).to_list(limit)
    return [DailyClose(**doc) for doc in docs]


@router.post("/admin/closing", response_model=DailyClose, status_code=201)
async def finalize_daily_close(
    input: DailyCloseRequest, owner: dict = Depends(require_owner)
) -> DailyClose:
    if input.date > datetime.now(IST).date():
        raise HTTPException(status_code=422, detail="close date cannot be in the future")
    if not input.approval_confirmed:
        raise HTTPException(status_code=422, detail="owner approval is required to finalize a close")
    day = input.date.isoformat()
    existing = await db.closings.find_one({"id": day}, {"_id": 0})
    if existing and existing.get("status") == "closed":
        raise HTTPException(status_code=409, detail="business day is already closed")

    snapshot = await _daily_close_snapshot(input.date, float(input.opening_cash))
    if not snapshot["expected_cash_available"]:
        raise HTTPException(
            status_code=409,
            detail="cash reconciliation cannot be finalized until all payment methods are recorded",
        )
    expected_closing_cash = snapshot["expected_closing_cash"]
    if expected_closing_cash is None:
        raise HTTPException(
            status_code=409,
            detail="expected closing cash is unavailable for this business day",
        )
    actual = float(input.actual_counted_cash)
    event = {
        "event_id": str(uuid.uuid4()),
        "action": "finalized",
        "performed_by": str(owner.get("email", owner["id"])),
        "performed_at": utcnow(),
        "snapshot": {
            "opening_cash": float(input.opening_cash),
            "expected_closing_cash": expected_closing_cash,
            "actual_counted_cash": actual,
            "cash_difference": round(actual - expected_closing_cash, 2),
            "net_operating_profit": snapshot["net_operating_profit"],
        },
    }
    history = list((existing or {}).get("audit_history", [])) + [event]
    doc = {
        "id": day,
        **snapshot,
        "status": "closed",
        "opening_cash": float(input.opening_cash),
        "actual_counted_cash": actual,
        "cash_difference": round(actual - expected_closing_cash, 2),
        "approved_by": str(owner.get("email", owner["id"])),
        "approved_at": utcnow(),
        "audit_history": history,
    }
    try:
        if existing:
            history = list(existing.get("audit_history", [])) + [event]
            await db.closings.update_one(
                {"id": day},
                {"$set": {**doc, "audit_history": history}},
            )
        else:
            await db.closings.insert_one(doc)
    except SupabaseError as exc:
        if exc.status_code == 409:
            raise HTTPException(status_code=409, detail="business day was closed concurrently") from exc
        raise
    return DailyClose(**doc)


@router.post("/admin/closing/{close_date}/reopen", response_model=DailyClose)
async def reopen_daily_close(
    close_date: date,
    input: ClosingReopenRequest,
    owner: dict = Depends(require_owner),
) -> DailyClose:
    day = close_date.isoformat()
    existing = await db.closings.find_one({"id": day}, {"_id": 0})
    if not existing or existing.get("status") != "closed":
        raise HTTPException(status_code=409, detail="business day is not currently closed")
    event = {
        "event_id": str(uuid.uuid4()),
        "action": "reopened",
        "reason": input.reason,
        "performed_by": str(owner.get("email", owner["id"])),
        "performed_at": utcnow(),
    }
    history = list(existing.get("audit_history", [])) + [event]
    await db.closings.update_one(
        {"id": day},
        {
            "$set": {
                "status": "reopened",
                "reopened_by": str(owner.get("email", owner["id"])),
                "reopened_at": utcnow(),
                "reopen_reason": input.reason,
                "audit_history": history,
            }
        },
    )
    reopened = await db.closings.find_one({"id": day}, {"_id": 0})
    if not reopened:
        raise HTTPException(status_code=500, detail="reopened close could not be loaded")
    return DailyClose(**reopened)


def _alert_specs(
    products: list[dict], sales_30: dict[str, int], sales_90: dict[str, int], today: date
) -> list[dict]:
    alerts = []
    expiry_limit = (today + timedelta(days=7)).isoformat()
    for product in products:
        product_id = str(product.get("id", ""))
        if not product_id:
            continue
        name = str(product.get("name", "Product"))
        stock = int(product.get("stock", 0) or 0)
        reorder = max(
            int(product.get("reorder_level", 0) or 0),
            int(product.get("safety_stock", 0) or 0),
        )
        if stock <= 0:
            alerts.append({"product_id": product_id, "kind": "out_of_stock", "severity": "critical", "title": f"{name} is out of stock", "detail": "Available stock is zero or below."})
        elif stock <= reorder:
            alerts.append({"product_id": product_id, "kind": "low_stock", "severity": "warning", "title": f"{name} is low on stock", "detail": f"{stock} on hand; configured reorder/safety level is {reorder}."})
        expiry = str(product.get("expiry_date", ""))
        if expiry and expiry < today.isoformat():
            alerts.append({"product_id": product_id, "kind": "expired", "severity": "critical", "title": f"{name} is expired", "detail": f"Recorded expiry date: {expiry}."})
        elif expiry and expiry <= expiry_limit:
            alerts.append({"product_id": product_id, "kind": "expiring", "severity": "warning", "title": f"{name} is approaching expiry", "detail": f"Recorded expiry date: {expiry}."})
        max_stock = int(product.get("max_stock", 0) or 0)
        if max_stock > 0 and stock > max_stock:
            alerts.append({"product_id": product_id, "kind": "excess_stock", "severity": "info", "title": f"{name} is above maximum stock", "detail": f"{stock} on hand; configured maximum is {max_stock}."})
        created_on = str(product.get("created_at", ""))[:10]
        try:
            created_date = date.fromisoformat(created_on)
            old_enough_for_dead_stock = (
                created_date <= today - timedelta(days=89)
            )
        except ValueError:
            created_date = None
            old_enough_for_dead_stock = False
        old_enough_for_slow_moving = (
            created_date is not None
            and created_date <= today - timedelta(days=29)
        )
        if (
            stock > 0
            and old_enough_for_dead_stock
            and int(sales_90.get(product_id, 0)) == 0
        ):
            alerts.append({"product_id": product_id, "kind": "dead_stock", "severity": "warning", "title": f"{name} has no recorded sales in 90 days", "detail": f"{stock} units are currently on hand."})
        elif (
            stock > reorder
            and old_enough_for_slow_moving
            and int(sales_30.get(product_id, 0)) <= 1
        ):
            alerts.append({"product_id": product_id, "kind": "slow_moving", "severity": "info", "title": f"{name} is moving slowly", "detail": f"{sales_30.get(product_id, 0)} units sold in the last 30 days."})
    return alerts


async def _reconcile_inventory_alerts() -> AlertReconcileResult:
    today = datetime.now(IST).date()
    start_30 = (today - timedelta(days=29)).isoformat()
    start_90 = (today - timedelta(days=89)).isoformat()
    products, transactions, previous = await __import__("asyncio").gather(
        _all("products"),
        _all("transactions", {"recorded_date": {"$gte": start_90, "$lte": today.isoformat()}}),
        _all("admin_alerts"),
    )
    sales_30: dict[str, int] = {}
    sales_90: dict[str, int] = {}
    for row in transactions:
        product_id = str(row.get("product_id", ""))
        if row.get("type") != "sale" or not product_id:
            continue
        quantity = int(row.get("quantity", 0) or 0)
        sales_90[product_id] = sales_90.get(product_id, 0) + quantity
        if str(row.get("recorded_date", "")) >= start_30:
            sales_30[product_id] = sales_30.get(product_id, 0) + quantity

    now = utcnow()
    current_specs = _alert_specs(products, sales_30, sales_90, today)
    current_ids = {f"{item['kind']}:{item['product_id']}" for item in current_specs}
    for spec in current_specs:
        alert_id = f"{spec['kind']}:{spec['product_id']}"
        old = await db.admin_alerts.find_one({"id": alert_id}, {"_id": 0})
        reactivated = bool(old and old.get("status") == "resolved")
        doc = {
            "id": alert_id,
            **spec,
            "status": "active",
            "acknowledged": False if reactivated else bool(old and old.get("acknowledged")),
            "created_at": now if not old or reactivated else old.get("created_at", now),
            "updated_at": now,
            "resolved_at": None,
        }
        await db.admin_alerts.update_one({"id": alert_id}, {"$set": doc}, upsert=True)

    resolved_count = 0
    for old in previous:
        if old.get("status") == "active" and str(old.get("id", "")) not in current_ids:
            resolved_count += 1
            await db.admin_alerts.update_one(
                {"id": old["id"]},
                {"$set": {"status": "resolved", "resolved_at": now, "updated_at": now}},
            )
    docs = await db.admin_alerts.find({}, {"_id": 0}).sort("updated_at", -1).to_list(2000)
    alerts = [InventoryAlert(**doc) for doc in docs]
    return AlertReconcileResult(
        active=sum(alert.status == "active" for alert in alerts),
        resolved=resolved_count,
        alerts=alerts,
    )


@router.get("/admin/alerts", response_model=list[InventoryAlert])
async def list_inventory_alerts(
    status: Literal["active", "resolved", "all"] = "active",
    owner: dict = Depends(require_owner),
) -> list[InventoryAlert]:
    query = {} if status == "all" else {"status": status}
    docs = await db.admin_alerts.find(query, {"_id": 0}).sort("updated_at", -1).to_list(2000)
    return [InventoryAlert(**doc) for doc in docs]


@router.post("/admin/alerts/reconcile", response_model=AlertReconcileResult)
async def reconcile_inventory_alerts(
    owner: dict = Depends(require_owner),
) -> AlertReconcileResult:
    return await _reconcile_inventory_alerts()


@router.post("/admin/alerts/{alert_id}/acknowledge", response_model=InventoryAlert)
async def acknowledge_inventory_alert(
    alert_id: str, owner: dict = Depends(require_owner)
) -> InventoryAlert:
    current = await db.admin_alerts.find_one({"id": alert_id}, {"_id": 0})
    if not current:
        raise HTTPException(status_code=404, detail="alert not found")
    if current.get("status") != "active":
        raise HTTPException(status_code=409, detail="resolved alerts cannot be acknowledged")
    await db.admin_alerts.update_one(
        {"id": alert_id},
        {
            "$set": {
                "acknowledged": True,
                "acknowledged_by": str(owner.get("email", owner["id"])),
                "acknowledged_at": utcnow(),
                "updated_at": utcnow(),
            }
        },
    )
    updated = await db.admin_alerts.find_one({"id": alert_id}, {"_id": 0})
    if not updated:
        raise HTTPException(status_code=500, detail="alert acknowledgment could not be loaded")
    return InventoryAlert(**updated)


@router.post("/cron/inventory-alerts")
async def cron_inventory_alerts(
    authorization: str | None = Header(default=None),
) -> dict[str, int]:
    secret = os.environ.get("CRON_SECRET") or os.environ.get("WEBHOOK_CRON_SECRET", "")
    token = authorization[7:] if authorization and authorization.startswith("Bearer ") else ""
    if not secret or not token or not hmac.compare_digest(token, secret):
        raise HTTPException(status_code=401, detail="unauthorized")
    result = await _reconcile_inventory_alerts()
    return {"active": result.active, "resolved": result.resolved}


@router.get("/admin/recommendations", response_model=RecommendationReport)
async def business_recommendations(
    owner: dict = Depends(require_owner),
) -> RecommendationReport:
    today = datetime.now(IST).date()
    current_start = today - timedelta(days=29)
    previous_start = today - timedelta(days=59)
    products, transactions, expenses, purchases = await asyncio.gather(
        _all("products"),
        _all(
            "transactions",
            {"recorded_date": {"$gte": previous_start.isoformat(), "$lte": today.isoformat()}},
        ),
        _all("expenses", {"occurred_on": {"$gte": previous_start.isoformat(), "$lte": today.isoformat()}}),
        _all("purchases"),
    )
    sales_30: dict[str, dict[str, float]] = {}
    revenue_30 = cogs_30 = 0.0
    revenue_previous = cogs_previous = 0.0
    for row in transactions:
        if row.get("type") != "sale":
            continue
        recorded = str(row.get("recorded_date", ""))
        amount = float(row.get("amount", 0) or 0)
        cost = float(row.get("cost", 0) or 0)
        if recorded >= current_start.isoformat():
            product_id = str(row.get("product_id", ""))
            values = sales_30.setdefault(product_id, {"qty": 0.0, "sales": 0.0, "profit": 0.0})
            values["qty"] += int(row.get("quantity", 0) or 0)
            values["sales"] += amount
            values["profit"] += amount - cost
            revenue_30 += amount
            cogs_30 += cost
        else:
            revenue_previous += amount
            cogs_previous += cost

    recommendations: list[Recommendation] = []
    for product in products:
        product_id = str(product.get("id", ""))
        if not product_id:
            continue
        stock = max(0, int(product.get("stock", 0) or 0))
        sold = sales_30.get(product_id, {"qty": 0.0, "sales": 0.0, "profit": 0.0})
        lead_days = int(product.get("supplier_lead_time_days", 7) or 0)
        safety = max(
            int(product.get("safety_stock", 0) or 0),
            int(product.get("reorder_level", 0) or 0),
        )
        daily_rate = sold["qty"] / 30
        reorder_qty = max(0, math.ceil(daily_rate * lead_days + safety - stock))
        if reorder_qty > 0:
            price = float(product.get("price", 0) or 0)
            cost = float(product.get("cost_price", 0) or 0)
            recommendations.append(
                Recommendation(
                    id=f"reorder:{product_id}",
                    kind="reorder",
                    title=f"Review reorder for {product.get('name', 'product')}",
                    reason="Current stock is below the demand-based lead-time target.",
                    evidence=[
                        f"{int(sold['qty'])} units sold in the last 30 days ({daily_rate:.2f}/day average).",
                        f"{stock} units on hand; {lead_days}-day supplier lead time; safety level {safety}.",
                        "Pending purchase orders are not tracked and are not deducted.",
                    ],
                    suggested_action=f"Consider ordering {reorder_qty} units; confirm supplier availability first.",
                    estimated_impact=round(reorder_qty * max(price - cost, 0), 2),
                    impact_note="Possible gross margin at current listed prices, not a forecast.",
                    confidence="estimated",
                )
            )
        if stock > 0 and sold["qty"] == 0:
            recommendations.append(
                Recommendation(
                    id=f"slow:{product_id}",
                    kind="slow_moving",
                    title=f"Review purchasing for {product.get('name', 'product')}",
                    reason="No sales for this product were recorded in the last 30 days.",
                    evidence=[f"{stock} units currently on hand.", "Based on recorded sale transactions only."],
                    suggested_action="Review demand and existing stock before placing another purchase.",
                    confidence="observed",
                )
            )
        if sold["qty"] > 0 and sold["profit"] > 0:
            margin = sold["profit"] / sold["sales"] * 100 if sold["sales"] else 0
            if margin >= 25:
                recommendations.append(
                    Recommendation(
                        id=f"margin:{product_id}",
                        kind="high_margin",
                        title=f"{product.get('name', 'Product')} has a strong recorded margin",
                        reason="Recorded sales show a gross margin of at least 25%.",
                        evidence=[
                            f"{int(sold['qty'])} units sold in the last 30 days.",
                            f"Recorded gross margin: {margin:.1f}%.",
                        ],
                        suggested_action="Review shelf availability and continue monitoring actual sell-through.",
                        estimated_impact=round(sold["profit"], 2),
                        impact_note="Recorded gross profit during the period.",
                        confidence="observed",
                    )
                )

    vendor_prices: dict[str, dict[str, tuple[float, str]]] = {}
    for purchase in purchases:
        product_id = str(purchase.get("product_id", ""))
        vendor = str(purchase.get("vendor", "")).strip()
        if not product_id or not vendor:
            continue
        price = float(purchase.get("unit_cost", 0) or 0)
        if price <= 0:
            continue
        by_vendor = vendor_prices.setdefault(product_id, {})
        recorded_date = str(purchase.get("recorded_date", ""))
        prior = by_vendor.get(vendor)
        if prior is None or recorded_date >= prior[1]:
            by_vendor[vendor] = (price, recorded_date)
    product_names = {str(p.get("id", "")): str(p.get("name", "")) for p in products}
    for product_id, prices in vendor_prices.items():
        vendors = [(vendor, value[0]) for vendor, value in prices.items()]
        if len(vendors) < 2:
            continue
        vendors.sort(key=lambda item: item[1])
        cheaper, expensive = vendors[0], vendors[-1]
        if expensive[1] > cheaper[1]:
            recommendations.append(
                Recommendation(
                    id=f"supplier-price:{product_id}",
                    kind="supplier_price",
                    title=f"Compare suppliers for {product_names.get(product_id, 'product')}",
                    reason="Recorded purchase history shows different unit costs by supplier.",
                    evidence=[
                        f"{cheaper[0]}: ₹{cheaper[1]:.2f}/unit (most recent recorded price).",
                        f"{expensive[0]}: ₹{expensive[1]:.2f}/unit (most recent recorded price).",
                    ],
                    suggested_action="Verify comparable quality and terms before choosing a supplier.",
                    estimated_impact=round((expensive[1] - cheaper[1]), 2),
                    impact_note="Per-unit difference between recorded supplier prices.",
                    confidence="observed",
                )
            )

    current_expenses: dict[str, int] = {}
    previous_expenses: dict[str, int] = {}
    for row in expenses:
        if row.get("status", "posted") != "posted":
            continue
        category = str(row.get("category", "Other"))
        amount = int(row.get("amount_paise", 0) or 0)
        if str(row.get("occurred_on", "")) >= current_start.isoformat():
            current_expenses[category] = current_expenses.get(category, 0) + amount
        else:
            previous_expenses[category] = previous_expenses.get(category, 0) + amount
    for category, current in current_expenses.items():
        previous = previous_expenses.get(category, 0)
        increase = current - previous
        if previous > 0 and increase > 0 and increase / previous >= 0.2:
            recommendations.append(
                Recommendation(
                    id=f"expense-trend:{category}",
                    kind="expense_increase",
                    title=f"{category} expenses increased",
                    reason="Recorded spending is at least 20% higher than the preceding 30-day period.",
                    evidence=[
                        f"Last 30 days: ₹{_money(current):,.2f}.",
                        f"Previous 30 days: ₹{_money(previous):,.2f}.",
                    ],
                    suggested_action="Review the underlying entries and confirm whether the increase is expected.",
                    estimated_impact=_money(increase),
                    impact_note="Observed increase versus the prior 30-day period.",
                    confidence="observed",
                )
            )

    gross_margin_rate = (revenue_30 - cogs_30) / revenue_30 if revenue_30 > 0 else 0
    if gross_margin_rate > 0 and any(
        int(row.get("amount_paise", 0) or 0) > 0
        for row in expenses
        if row.get("status", "posted") == "posted"
        and str(row.get("occurred_on", "")) >= current_start.isoformat()
    ):
        daily_expense = sum(
            int(row.get("amount_paise", 0) or 0)
            for row in expenses
            if row.get("status", "posted") == "posted"
            and str(row.get("occurred_on", "")) >= current_start.isoformat()
        ) / 100 / 30
        recommendations.append(
            Recommendation(
                id="break-even-daily-sales",
                kind="break_even",
                title="Estimated daily sales needed to cover recorded operating expenses",
                reason="Uses the observed gross-margin rate and average recorded operating expenses for the last 30 days.",
                evidence=[
                    f"Recorded gross-margin rate: {gross_margin_rate * 100:.1f}%.",
                    f"Average recorded operating expenses: ₹{daily_expense:,.2f}/day.",
                ],
                suggested_action="Use as a planning reference; this is not a forecast or finalized accounting target.",
                estimated_impact=round(daily_expense / gross_margin_rate, 2),
                impact_note="Estimated daily sales break-even against recorded operating expenses only.",
                confidence="estimated",
            )
        )

    recommendations.sort(
        key=lambda item: (
            {"reorder": 0, "expense_increase": 1, "break_even": 2}.get(item.kind, 3),
            item.title.lower(),
        )
    )
    return RecommendationReport(
        generated_at=utcnow(),
        period_start=current_start.isoformat(),
        period_end=today.isoformat(),
        items=recommendations[:100],
        limitations=[
            "Pending purchase orders, returns, wastage, and supplier/customer balances are not recorded.",
            "Only the configured single store is represented; branch comparisons are unavailable.",
            "Recommendations do not trigger purchases or other financial actions.",
            f"Previous-period recorded gross profit was ₹{revenue_previous - cogs_previous:,.2f}; all amounts depend on recorded history.",
        ],
    )
