from datetime import datetime, timezone

from lib.supabase_db import _aggregate, _document_id, _matches, _update_document


def test_matches_supports_logical_regex_and_range_filters():
    document = {
        "_id": "p-1",
        "name": "Fresh Milk",
        "category": "Milk & Dairy",
        "created_at": datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat(),
    }

    assert _matches(
        document,
        {
            "$or": [
                {"name": {"$regex": "milk", "$options": "i"}},
                {"brand": "Vijaya"},
            ],
            "created_at": {"$gte": datetime(2026, 1, 1, tzinfo=timezone.utc)},
        },
    )
    assert not _matches(document, {"_id": "other"})


def test_update_supports_increment_set_and_array_operations():
    current = {"_id": "customer-1", "points": 2, "skip_dates": ["2026-01-01"]}

    updated = _update_document(
        current,
        {
            "$inc": {"points": 3},
            "$addToSet": {"skip_dates": "2026-01-02"},
        },
    )
    updated = _update_document(updated, {"$pull": {"skip_dates": "2026-01-01"}})

    assert updated == {
        "_id": "customer-1",
        "points": 5,
        "skip_dates": ["2026-01-02"],
    }


def test_aggregate_groups_and_sums_documents():
    result = _aggregate(
        [
            {"type": "sale", "amount": 20},
            {"type": "sale", "amount": 30},
            {"type": "print", "amount": 10},
        ],
        [
            {
                "$group": {
                    "_id": "$type",
                    "total": {"$sum": "$amount"},
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"total": -1}},
        ],
    )

    assert result == [
        {"_id": "sale", "total": 50, "count": 2},
        {"_id": "print", "total": 10, "count": 1},
    ]


def test_document_ids_preserve_collection_uniqueness_keys():
    assert _document_id({"date": "2026-01-02"}, "reports") == "2026-01-02"
    assert (
        _document_id(
            {"date": "2026-01-02", "subscription_id": "sub-1"}, "milk_days"
        )
        == "2026-01-02:sub-1"
    )
