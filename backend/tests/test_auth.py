import logging

import pytest
from fastapi import HTTPException, Response

from models.ops import LoginRequest
from routers import auth as auth_module
from routers.auth import _owner_info


def test_owner_access_uses_supabase_app_metadata_role():
    owner = _owner_info(
        {"email": "owner@example.com", "app_metadata": {"role": "owner"}}
    )

    assert owner.email == "owner@example.com"
    assert owner.role == "owner"

    with pytest.raises(HTTPException) as exc_info:
        _owner_info({"email": "user@example.com", "app_metadata": {}})

    assert exc_info.value.status_code == 403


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
