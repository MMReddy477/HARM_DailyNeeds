from copy import deepcopy
from datetime import date

import pytest

from routers import admin_finance
from seed_dashboard_demo import build_documents


def test_demo_history_is_repeatable_consistent_and_does_not_edit_products():
    products = [{"id": "pen", "name": "Pen", "category": "Stationery", "price": 50, "cost_price": 30, "stock": 20}]
    original = deepcopy(products)
    documents = build_documents(products, date(2026, 11, 30), days=2)
    assert documents == build_documents(products, date(2026, 11, 30), days=2)
    assert products == original
    assert len(documents) == 27
    assert {row["collection_name"] for row in documents} == {"bills", "transactions", "expenses", "settings"}
    assert all(row["data"]["is_demo"] is True for row in documents)
    bills = {row["document_id"]: row["data"] for row in documents if row["collection_name"] == "bills"}
    for row in documents:
        if row["collection_name"] == "transactions":
            transaction = row["data"]
            bill = bills[transaction["bill_id"]]
            assert transaction["amount"] == bill["subtotal"] == bill["total"]
            assert bill["profit"] == round(transaction["amount"] - transaction["cost"], 2)


@pytest.mark.asyncio
async def test_demo_ledger_filters_every_source_collection(monkeypatch):
    queries = []

    async def fake_all(collection, query=None):
        queries.append((collection, query))
        return []

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    assert await admin_finance._ledger_items(demo_only=True) == []
    assert len(queries) == 4
    assert all(query == {"is_demo": True} for _, query in queries)


@pytest.mark.asyncio
async def test_business_only_ledger_excludes_demo_records_from_every_source(monkeypatch):
    queries = []

    async def fake_all(collection, query=None):
        queries.append(query)
        return []

    monkeypatch.setattr(admin_finance, "_all", fake_all)
    assert await admin_finance._ledger_items(exclude_demo=True) == []
    assert queries == [{"is_demo": {"$ne": True}}] * 4
