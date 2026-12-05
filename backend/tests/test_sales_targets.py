import pytest
from pydantic import ValidationError

from models.extras import StoreSettings
from routers import reports


@pytest.mark.asyncio
async def test_sales_targets_round_trip_through_store_settings(monkeypatch):
    class Settings:
        document = {"id": "store", "business_name": "Existing store"}

        async def find_one(self, query):
            return dict(self.document)

        async def update_one(self, query, update, upsert=False):
            self.document.update(update["$set"])

    monkeypatch.setattr(reports.db, "settings", Settings())
    existing = await reports.get_settings(owner={})
    assert existing.daily_sales_target == 0
    assert existing.monthly_sales_target == 0

    await reports.put_settings(
        existing.model_copy(update={"daily_sales_target": 15000, "weekly_sales_target": 90000, "monthly_sales_target": 500000}),
        owner={},
    )
    saved = await reports.get_settings(owner={})
    assert saved.daily_sales_target == 15000
    assert saved.weekly_sales_target == 90000
    assert saved.monthly_sales_target == 500000
    assert saved.business_name == "Existing store"


@pytest.mark.parametrize("field", ["daily_sales_target", "weekly_sales_target", "monthly_sales_target"])
@pytest.mark.parametrize("amount", [-1, float("nan"), float("inf")])
def test_sales_targets_reject_invalid_amounts(field, amount):
    with pytest.raises(ValidationError):
        StoreSettings(**{field: amount})
