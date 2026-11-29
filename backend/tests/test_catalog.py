from datetime import datetime, timezone

from models.catalog import product_from_doc


def test_product_from_doc_parses_supabase_iso_timestamps():
    product = product_from_doc(
        {
            "id": "product-1",
            "name": "Milk",
            "category": "Dairy",
            "price": 25,
            "created_at": "2026-11-29T08:15:00Z",
            "updated_at": "2026-11-29T08:15:00+00:00",
        }
    )

    assert product.created_at == datetime(2026, 11, 29, 8, 15, tzinfo=timezone.utc)
    assert product.updated_at == datetime(2026, 11, 29, 8, 15, tzinfo=timezone.utc)
