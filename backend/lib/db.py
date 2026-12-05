"""Supabase Postgres document store and Auth bootstrap."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from lib.supabase_client import (
    SupabaseError,
    auth_create_owner,
    auth_password_login,
    supabase_request,
    upsert_public_user_role,
)
from lib.supabase_db import db

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger(__name__)


async def verify_connection() -> None:
    try:
        await supabase_request(
            "GET",
            "/rest/v1/harm_documents",
            service_role=True,
            params={"select": "document_id", "limit": "1"},
        )
    except Exception:
        logger.exception("Supabase database connection failed")
        raise
    logger.info("Supabase database connection successful")


async def ensure_initial_owner() -> None:
    email = os.getenv("SUPABASE_OWNER_EMAIL", "").strip().lower()
    password = os.getenv("SUPABASE_OWNER_PASSWORD", "")
    missing = []
    if not email:
        missing.append("SUPABASE_OWNER_EMAIL")
    if not password:
        missing.append("SUPABASE_OWNER_PASSWORD")
    if missing:
        logger.warning(
            "Initial owner was not provisioned; missing environment variables: %s",
            ", ".join(missing),
        )
        return

    try:
        user = await auth_create_owner(email, password)
    except SupabaseError as exc:
        if exc.status_code in {400, 409, 422} and any(
            phrase in str(exc).lower()
            for phrase in ("already", "exists", "registered")
        ):
            logger.info("The configured Supabase Auth owner already exists.")
            try:
                session = await auth_password_login(email, password)
                user = session.get("user") or {}
            except Exception:
                logger.exception(
                    "Could not authenticate the existing configured Supabase Auth owner"
                )
                raise
        else:
            logger.exception("Could not provision the configured Supabase Auth owner")
            raise

    user_id = user.get("id") if isinstance(user, dict) else None
    if not isinstance(user_id, str) or not user_id:
        raise RuntimeError("Supabase Auth did not return an id for the configured owner.")
    await upsert_public_user_role(user_id, email, "super_admin")
    logger.info("Configured the initial owner in Supabase Auth and public.users.")


async def ensure_indexes() -> None:
    # Indexes and constraints are managed by the checked-in Supabase SQL migration.
    return None
