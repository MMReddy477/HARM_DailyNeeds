import logging

import pytest
from fastapi import HTTPException, Response

from lib import db as db_module
from lib import supabase_client
from models.ops import LoginRequest
from routers import auth as auth_module


@pytest.mark.asyncio
async def test_public_user_role_lookup_uses_normalized_email(monkeypatch):
    request_args = {}

    async def fake_request(method, path, **kwargs):
        request_args.update(method=method, path=path, **kwargs)
        return [{"role": "super_admin"}]

    monkeypatch.setattr(supabase_client, "supabase_request", fake_request)

    role = await supabase_client.get_public_user_role(" MMREDDY477@GMAIL.COM ")

    assert role == "super_admin"
    assert request_args["method"] == "GET"
    assert request_args["path"] == "/rest/v1/users"
    assert request_args["service_role"] is True
    assert request_args["params"]["email"] == "eq.mmreddy477@gmail.com"


@pytest.mark.asyncio
async def test_admin_access_uses_public_users_role_not_auth_metadata(monkeypatch):
    async def get_role(email):
        assert email == "owner@example.com"
        return "super_admin"

    monkeypatch.setattr(auth_module, "get_public_user_role", get_role)
    owner = await auth_module._admin_info(
        {"email": "OWNER@example.com", "app_metadata": {"role": "customer"}}
    )

    assert owner.email == "owner@example.com"
    assert owner.role == "super_admin"


@pytest.mark.asyncio
async def test_admin_access_denies_non_super_admin_role(monkeypatch):
    async def get_role(email):
        return "owner"

    monkeypatch.setattr(auth_module, "get_public_user_role", get_role)
    with pytest.raises(HTTPException) as exc_info:
        await auth_module._admin_info({"email": "user@example.com"})

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "super_admin access required"


@pytest.mark.asyncio
async def test_admin_role_lookup_error_is_logged_and_returned(monkeypatch, caplog):
    async def successful_auth(email, password):
        return {
            "user": {"email": "owner@example.com"},
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
        }

    async def fail_role_lookup(email):
        raise auth_module.SupabaseError(403, "permission denied for table users")

    monkeypatch.setattr(auth_module, "auth_password_login", successful_auth)
    monkeypatch.setattr(auth_module, "get_public_user_role", fail_role_lookup)
    login_input = LoginRequest(email="owner@example.com", password="valid-password")

    with caplog.at_level(logging.ERROR, logger="routers.auth"):
        with pytest.raises(HTTPException) as exc_info:
            await auth_module.login(login_input, Response())

    assert exc_info.value.status_code == 503
    assert "permission denied for table users" in exc_info.value.detail
    assert "permission denied for table users" in caplog.text


@pytest.mark.asyncio
async def test_login_returns_401_when_supabase_auth_rejects_credentials(monkeypatch):
    async def reject_login(email, password):
        raise auth_module.SupabaseError(401, "Invalid login credentials")

    monkeypatch.setattr(auth_module, "auth_password_login", reject_login)
    login_input = LoginRequest(email="owner@example.com", password="bad-password")

    with pytest.raises(HTTPException) as exc_info:
        await auth_module.login(login_input, Response())

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid email or password"


@pytest.mark.asyncio
async def test_login_logs_missing_configuration_without_logging_password(
    monkeypatch, caplog
):
    async def fail_login(email, password):
        raise RuntimeError(
            "Missing required Supabase environment variables: "
            "SUPABASE_SERVICE_ROLE_KEY"
        )

    monkeypatch.setattr(auth_module, "auth_password_login", fail_login)
    password = "never-log-this-password"
    login_input = LoginRequest(email="owner@example.com", password=password)

    with caplog.at_level(logging.ERROR, logger="routers.auth"):
        with pytest.raises(HTTPException) as exc_info:
            await auth_module.login(login_input, Response())

    assert exc_info.value.status_code == 503
    assert "SUPABASE_SERVICE_ROLE_KEY" in caplog.text
    assert password not in caplog.text


@pytest.mark.asyncio
async def test_owner_bootstrap_provisions_the_required_super_admin_role(monkeypatch):
    monkeypatch.setenv("SUPABASE_OWNER_EMAIL", " OWNER@example.com ")
    monkeypatch.setenv("SUPABASE_OWNER_PASSWORD", "configured-password")
    provisioned = []

    async def create_owner(email, password):
        assert email == "owner@example.com"
        assert password == "configured-password"
        return {"id": "auth-user-1"}

    async def save_role(user_id, email, role):
        provisioned.append((user_id, email, role))

    monkeypatch.setattr(db_module, "auth_create_owner", create_owner)
    monkeypatch.setattr(db_module, "upsert_public_user_role", save_role)

    await db_module.ensure_initial_owner()

    assert provisioned == [("auth-user-1", "owner@example.com", "super_admin")]


@pytest.mark.asyncio
async def test_existing_owner_is_reconciled_into_public_users(monkeypatch):
    monkeypatch.setenv("SUPABASE_OWNER_EMAIL", "owner@example.com")
    monkeypatch.setenv("SUPABASE_OWNER_PASSWORD", "configured-password")
    provisioned = []

    async def already_exists(email, password):
        raise supabase_client.SupabaseError(422, "User already registered")

    async def login(email, password):
        return {"user": {"id": "existing-auth-user"}}

    async def save_role(user_id, email, role):
        provisioned.append((user_id, email, role))

    monkeypatch.setattr(db_module, "auth_create_owner", already_exists)
    monkeypatch.setattr(db_module, "auth_password_login", login)
    monkeypatch.setattr(db_module, "upsert_public_user_role", save_role)

    await db_module.ensure_initial_owner()

    assert provisioned == [
        ("existing-auth-user", "owner@example.com", "super_admin")
    ]
