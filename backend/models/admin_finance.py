"""Financial and operational models for the owner admin workspace."""

from datetime import date as Date, datetime
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

from models.catalog import utcnow


def _today_ist() -> Date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


class ExpenseCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category: str = Field(min_length=2, max_length=80)
    business_category: str = Field(default="", max_length=80)
    payment_method: Literal["cash", "upi", "card", "bank"]
    occurred_on: Date = Field(default_factory=_today_ist)
    vendor: str = Field(default="", max_length=120)
    reference: str = Field(default="", max_length=120)
    note: str = Field(default="", max_length=500)

    @field_validator("category")
    @classmethod
    def clean_category(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 2:
            raise ValueError("category must contain at least two characters")
        return normalized

    @field_validator("business_category", "vendor", "reference", "note")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return value.strip()


class ExpenseReversalRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 5:
            raise ValueError("reason must contain at least five characters")
        return normalized


class ExpenseRecord(BaseModel):
    id: str
    amount: float
    amount_paise: int
    category: str
    business_category: str = ""
    payment_method: str
    occurred_on: str
    vendor: str = ""
    reference: str = ""
    note: str = ""
    entry_type: Literal["expense", "expense_reversal"] = "expense"
    status: str = "posted"
    original_expense_id: str = ""
    reversal_reason: str = ""
    created_by: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class LedgerEntry(BaseModel):
    id: str
    occurred_on: str
    created_at: datetime
    transaction_type: str
    reference: str = ""
    description: str = ""
    customer: str = ""
    supplier: str = ""
    amount: float
    payment_method: str = "unknown"
    status: str = "posted"
    financial: bool = True
    source: str
    details: dict = Field(default_factory=dict)


class LedgerPage(BaseModel):
    items: list[LedgerEntry]
    total: int
    page: int
    page_size: int


class DailyCloseRequest(BaseModel):
    date: Date = Field(default_factory=_today_ist)
    opening_cash: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    actual_counted_cash: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    approval_confirmed: bool


class ClosingReopenRequest(BaseModel):
    reason: str = Field(min_length=8, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 8:
            raise ValueError("reason must contain at least eight characters")
        return normalized


class DailyClose(BaseModel):
    date: str
    status: Literal["open", "closed", "reopened"]
    opening_cash: float | None
    opening_cash_recorded: bool = False
    cash_sales: float | None
    cash_sales_complete: bool = False
    expected_cash_available: bool = False
    unknown_payment_count: int = 0
    cash_expenses: float
    cash_purchases: float = 0
    upi_collections: float | None = None
    expected_closing_cash: float | None
    actual_counted_cash: float | None = None
    cash_difference: float | None = None
    total_sales: float
    gross_profit: float | None
    operating_expenses: float
    net_operating_profit: float | None
    approved_by: str = ""
    approved_at: datetime | None = None
    audit_history: list[dict] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class InventoryAlert(BaseModel):
    id: str
    product_id: str
    product_name: str
    kind: str
    severity: Literal["critical", "warning", "info"]
    title: str
    detail: str
    status: Literal["active", "resolved"]
    acknowledged: bool = False
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class AlertReconcileResult(BaseModel):
    active: int
    resolved: int
    alerts: list[InventoryAlert]


class Recommendation(BaseModel):
    id: str
    kind: str
    title: str
    reason: str
    evidence: list[str]
    suggested_action: str
    estimated_impact: float | None = None
    impact_note: str = ""
    confidence: Literal["observed", "estimated"]


class RecommendationReport(BaseModel):
    generated_at: datetime
    period_start: str
    period_end: str
    items: list[Recommendation]
    limitations: list[str] = Field(default_factory=list)
