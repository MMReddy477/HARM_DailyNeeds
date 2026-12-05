"""Catalog models: products and customer reviews."""
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | str | None) -> datetime | None:
    # Supabase JSONB records return datetime values as ISO strings.
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class Product(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    category: str
    subcategory: str = ""
    brand: str = ""
    price: float
    unit: str = "per piece"
    image: str = ""
    description: str = ""
    stock: int = 0
    is_best_seller: bool = False
    is_new: bool = False
    available: bool = True
    cost_price: float = 0
    reorder_level: int = 5
    max_stock: int = Field(default=0, ge=0)
    safety_stock: int = Field(default=0, ge=0)
    supplier_lead_time_days: int = Field(default=7, ge=0, le=365)
    expiry_date: str = ""  # YYYY-MM-DD, dairy/perishables only
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


def product_from_doc(doc: dict) -> Product:
    doc.pop("_id", None)
    doc["created_at"] = _aware(doc.get("created_at"))
    doc["updated_at"] = _aware(doc.get("updated_at"))
    return Product(**doc)


class ProductCreate(BaseModel):
    name: str
    category: str
    subcategory: str = ""
    brand: str = ""
    price: float = Field(ge=0, allow_inf_nan=False)
    unit: str = "per piece"
    image: str = ""
    description: str = ""
    stock: int = Field(default=0, ge=0)
    is_best_seller: bool = False
    is_new: bool = False
    available: bool = True
    cost_price: float = Field(default=0, ge=0, allow_inf_nan=False)
    reorder_level: int = Field(default=5, ge=0)
    max_stock: int = Field(default=0, ge=0)
    safety_stock: int = Field(default=0, ge=0)
    supplier_lead_time_days: int = Field(default=7, ge=0, le=365)
    expiry_date: str = ""  # YYYY-MM-DD, dairy/perishables only


class ProductUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    subcategory: str | None = None
    brand: str | None = None
    price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    unit: str | None = None
    image: str | None = None
    description: str | None = None
    stock: int | None = Field(default=None, ge=0)
    is_best_seller: bool | None = None
    is_new: bool | None = None
    available: bool | None = None
    cost_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    reorder_level: int | None = Field(default=None, ge=0)
    max_stock: int | None = Field(default=None, ge=0)
    safety_stock: int | None = Field(default=None, ge=0)
    supplier_lead_time_days: int | None = Field(default=None, ge=0, le=365)
    expiry_date: str | None = None


class Review(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    rating: int = Field(ge=1, le=5)
    comment: str
    created_at: datetime = Field(default_factory=utcnow)


def review_from_doc(doc: dict) -> Review:
    doc.pop("_id", None)
    doc["created_at"] = _aware(doc.get("created_at"))
    return Review(**doc)


class ReviewCreate(BaseModel):
    name: str
    rating: int = Field(ge=1, le=5)
    comment: str
