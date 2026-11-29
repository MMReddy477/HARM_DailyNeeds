"""Copy existing MongoDB collections into a Supabase-compatible JSONB staging table.

Usage:
  python migrate_to_supabase.py

Requires MONGO_URL/MONGODB_URI and SUPABASE_DATABASE_URL.
Run supabase/migrations/001_mongo_compat_schema.sql first.
"""

import asyncio
import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from bson import ObjectId
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(Path(__file__).parent / ".env")

COLLECTIONS = (
    "status_checks", "products", "customers", "milk_subscriptions", "milk_days",
    "milk_locks", "milk_payments", "banners", "reviews", "transactions", "users",
    "sessions", "ai_chats", "files", "print_orders", "kits", "reports",
    "cron_runs", "bills", "price_changes", "settings", "purchases", "stock_emails",
)


def jsonable(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


async def migrate():
    mongo_url = os.getenv("MONGO_URL") or os.getenv("MONGODB_URI")
    postgres_url = os.getenv("SUPABASE_DATABASE_URL")
    if not mongo_url:
        raise RuntimeError("Set MONGO_URL or MONGODB_URI")
    if not postgres_url:
        raise RuntimeError("Set SUPABASE_DATABASE_URL")

    mongo = AsyncIOMotorClient(mongo_url)
    db = mongo[os.getenv("DB_NAME", "harm_daily_needs")]

    async with await psycopg.AsyncConnection.connect(postgres_url) as connection:
        for collection_name in COLLECTIONS:
            collection = db[collection_name]
            count = 0
            async for document in collection.find({}):
                data = jsonable(document)
                mongo_id = str(document["_id"]) if "_id" in document else None
                data.pop("_id", None)
                document_id = str(
                    data.get("id")
                    or data.get("phone")
                    or data.get("date")
                    or data.get("token")
                    or mongo_id
                    or ""
                )
                await connection.execute(
                    """
                    insert into public.harm_documents
                      (collection_name, document_id, data, mongo_id)
                    values (%s, nullif(%s, ''), %s::jsonb, %s)
                    on conflict (collection_name, document_id) do update
                    set data = excluded.data,
                        mongo_id = excluded.mongo_id,
                        migrated_at = timezone('utc', now())
                    """,
                    (collection_name, document_id, json.dumps(data, ensure_ascii=False), mongo_id),
                )
                count += 1
            await connection.commit()
            print(f"{collection_name}: migrated {count} documents")
    mongo.close()


if __name__ == "__main__":
    asyncio.run(migrate())
