"""Private Supabase Storage integration for product and print-order files."""

import os
from urllib.parse import quote

from lib.supabase_client import supabase_request

APP_PREFIX = "harm-daily-needs"


def _bucket() -> str:
    return os.getenv("SUPABASE_STORAGE_BUCKET", "harm-daily-needs").strip()


async def put_object(path: str, data: bytes, content_type: str) -> dict[str, str]:
    bucket = quote(_bucket(), safe="")
    object_path = quote(path, safe="/")
    await supabase_request(
        "POST",
        f"/storage/v1/object/{bucket}/{object_path}",
        service_role=True,
        headers={"Content-Type": content_type, "x-upsert": "true"},
        content=data,
    )
    return {"path": path, "content_type": content_type}


async def get_object(path: str) -> tuple[bytes, str]:
    bucket = quote(_bucket(), safe="")
    object_path = quote(path, safe="/")
    response = await supabase_request(
        "GET",
        f"/storage/v1/object/{bucket}/{object_path}",
        service_role=True,
    )
    if not isinstance(response, bytes):
        raise RuntimeError("Supabase Storage returned an invalid object body.")
    return response, "application/octet-stream"


async def init_storage() -> None:
    bucket = quote(_bucket(), safe="")
    await supabase_request(
        "GET",
        f"/storage/v1/bucket/{bucket}",
        service_role=True,
    )
