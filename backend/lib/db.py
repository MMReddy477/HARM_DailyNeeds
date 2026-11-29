"""Supabase Postgres document store and Auth bootstrap."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from lib.supabase_client import SupabaseError, auth_create_owner, supabase_request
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
        await auth_create_owner(email, password)
    except SupabaseError as exc:
        if exc.status_code in {400, 409, 422} and any(
            phrase in str(exc).lower()
            for phrase in ("already", "exists", "registered")
        ):
            logger.info("The configured Supabase Auth owner already exists.")
            return
        logger.exception("Could not provision the configured Supabase Auth owner")
        raise
    logger.info("Created the initial owner in Supabase Auth.")


async def ensure_indexes() -> None:
    # Indexes and constraints are managed by the checked-in Supabase SQL migration.
    return None
