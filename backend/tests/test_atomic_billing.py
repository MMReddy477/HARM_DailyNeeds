import pytest
from fastapi import HTTPException
from types import SimpleNamespace

from lib import supabase_client
from models.extras import BillCreate, BillLine
from models.ops import TransactionCreate
from routers import admin_ops
from routers import revenue as revenue_router


@pytest.mark.asyncio
async def test_billing_retries_replay_the_same_invoice_without_reducing_stock_twice(monkeypatch):
    stored = {}
    calls = []

    class Bills:
        async def find_one(self, query):
            return stored.get(query["id"])

    class Settings:
        async def find_one(self, query):
            return {"tax_percent": 0}

    class Products:
        async def find_one(self, query):
            return {"id": "p1", "name": "Pen", "price": 20, "cost_price": 10, "stock": 1}

    async def rpc(method, path, **kwargs):
        calls.append(path)
        bill = kwargs["json"]["p_bill"]
        stored[bill["id"]] = bill
        return bill

    monkeypatch.setattr(admin_ops, "db", SimpleNamespace(bills=Bills(), settings=Settings(), products=Products()))
    monkeypatch.setattr(admin_ops, "supabase_request", rpc)
    payload = {"items": [{"product_id": "p1", "qty": 1}], "idempotency_key": "retry-key"}
    first = await admin_ops.create_bill(BillCreate(**payload), owner={"id": "owner1"})
    replay = await admin_ops.create_bill(BillCreate(**payload), owner={"id": "owner1"})
    assert first.id == replay.id
    assert first.number == replay.number
    assert len(calls) == 1
    with pytest.raises(HTTPException) as conflict:
        await admin_ops.create_bill(BillCreate(**{**payload, "customer_name": "different"}), owner={"id": "owner1"})
    assert conflict.value.status_code == 409


@pytest.mark.asyncio
async def test_pos_persists_bill_and_stock_through_one_atomic_database_call(monkeypatch):
    calls = []

    class Settings:
        async def find_one(self, query):
            return {"tax_percent": 10}

    class Products:
        async def find_one(self, query):
            return {
                "id": query["id"],
                "name": "Milk",
                "price": 28,
                "cost_price": 20,
                "stock": 5,
                "category": "Milk & Dairy",
            }

    class Database:
        settings = Settings()
        products = Products()

    async def create_bill(method, path, **kwargs):
        calls.append((method, path, kwargs))
        return kwargs["json"]["p_bill"]

    monkeypatch.setattr(admin_ops, "db", Database())
    monkeypatch.setattr(supabase_client, "supabase_request", create_bill)
    monkeypatch.setattr(admin_ops, "supabase_request", create_bill)

    result = await admin_ops.create_bill(
        BillCreate(
            items=[BillLine(product_id="product-1", qty=2)],
            payment_mode="cash",
        ),
        owner={"id": "owner-1"},
    )

    assert result.items[0].name == "Milk"
    assert result.subtotal == 56
    assert result.tax == 5.6
    assert result.total == 61.6
    assert result.profit == 16
    assert len(calls) == 1
    assert calls[0][0:2] == ("POST", "/rest/v1/rpc/harm_create_bill")
    assert calls[0][2]["service_role"] is True


@pytest.mark.asyncio
async def test_manual_product_sale_uses_atomic_stock_and_transaction_rpc(monkeypatch):
    calls = []

    class Transactions:
        async def insert_one(self, document):
            raise AssertionError("product sales must not use a separate transaction insert")

    class Database:
        transactions = Transactions()

    async def create_sale(method, path, **kwargs):
        calls.append((method, path, kwargs))
        transaction = kwargs["json"]["p_transaction"].copy()
        transaction.update({"product_name": "Milk", "category": "Dairy", "cost": 40})
        return transaction

    monkeypatch.setattr(revenue_router, "db", Database())
    monkeypatch.setattr(revenue_router, "supabase_request", create_sale)

    result = await revenue_router.create_transaction(
        TransactionCreate(
            type="sale",
            amount=56,
            quantity=2,
            product_id="product-1",
        ),
        owner={"id": "owner-1"},
    )

    assert result.product_name == "Milk"
    assert result.cost == 40
    assert len(calls) == 1
    assert calls[0][0:2] == ("POST", "/rest/v1/rpc/harm_create_sale_transaction")
    assert calls[0][2]["service_role"] is True
