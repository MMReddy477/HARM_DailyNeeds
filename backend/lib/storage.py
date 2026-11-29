"""Upload storage: Supabase Storage when configured, otherwise local filesystem."""

import asyncio
import logging
import os
from pathlib import Path, PurePosixPath
import httpx

logger = logging.getLogger(__name__)

APP_PREFIX = "harm-daily-needs"
STORAGE_ROOT = Path(
    os.environ.get("UPLOADS_DIR", Path(__file__).resolve().parents[1] / "uploads")
).resolve()
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
SUPABASE_STORAGE_BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "harm-daily-needs").strip()
USE_SUPABASE_STORAGE = bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)


def _object_path(path: str) -> Path:
    object_name = PurePosixPath(path)
    if object_name.is_absolute() or not object_name.parts or any(part in {"", ".", ".."} for part in object_name.parts):
        raise ValueError("Invalid storage path")

    target = STORAGE_ROOT.joinpath(*object_name.parts).resolve()
    try:
        target.relative_to(STORAGE_ROOT)
    except ValueError as exc:
        raise ValueError("Invalid storage path") from exc
    return target


def _put(path: str, data: bytes, content_type: str) -> dict[str, str]:
    target = _object_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    try:
        temporary.write_bytes(data)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return {"path": path, "content_type": content_type}


def _get(path: str) -> tuple[bytes, str]:
    target = _object_path(path)
    return target.read_bytes(), "application/octet-stream"


async def put_object(path: str, data: bytes, content_type: str) -> dict[str, str]:
    if USE_SUPABASE_STORAGE:
        url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_STORAGE_BUCKET}/{path}"
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, headers=headers, content=data)
        response.raise_for_status()
        return {"path": path, "content_type": content_type}
    return await asyncio.to_thread(_put, path, data, content_type)


async def get_object(path: str) -> tuple[bytes, str]:
    if USE_SUPABASE_STORAGE:
        url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_STORAGE_BUCKET}/{path}"
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, headers=headers)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "application/octet-stream")
        return response.content, content_type
    return await asyncio.to_thread(_get, path)


async def init_storage() -> None:
    if USE_SUPABASE_STORAGE:
        url = f"{SUPABASE_URL}/storage/v1/bucket/{SUPABASE_STORAGE_BUCKET}"
        headers = {
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        }
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(url, headers=headers)
            if response.status_code == 404:
                async with httpx.AsyncClient(timeout=30) as client:
                    response = await client.post(
                        f"{SUPABASE_URL}/storage/v1/bucket",
                        headers=headers,
                        json={"id": SUPABASE_STORAGE_BUCKET, "name": SUPABASE_STORAGE_BUCKET, "public": False},
                    )
                    response.raise_for_status()
            elif response.status_code >= 400:
                response.raise_for_status()
        except Exception:
            logger.exception("Supabase upload storage is unavailable")
            return
        logger.info("Supabase upload storage ready at bucket=%s", SUPABASE_STORAGE_BUCKET)
        return
    try:
        await asyncio.to_thread(STORAGE_ROOT.mkdir, parents=True, exist_ok=True)
    except OSError:
        logger.exception("Local upload storage is unavailable at %s", STORAGE_ROOT)
        return
    logger.info("Local upload storage ready at %s", STORAGE_ROOT)
