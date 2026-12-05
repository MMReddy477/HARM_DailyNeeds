"""Small async Supabase REST client for database, storage, and Auth APIs."""

import os
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx


class SupabaseError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _configuration() -> tuple[str, str, str]:
    configured_url = os.getenv("SUPABASE_URL", "").strip()
    supabase_url = ""
    if configured_url:
        parsed_url = urlsplit(configured_url)
        if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise RuntimeError(
                "SUPABASE_URL must be a valid Supabase project base URL."
            )
        supabase_url = urlunsplit(
            (parsed_url.scheme, parsed_url.netloc, "", "", "")
        )

    config = {
        "SUPABASE_URL": supabase_url,
        "SUPABASE_ANON_KEY": os.getenv("SUPABASE_ANON_KEY", "").strip(),
        "SUPABASE_SERVICE_ROLE_KEY": os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", ""
        ).strip(),
    }
    missing = [name for name, value in config.items() if not value]
    if missing:
        raise RuntimeError(
            "Missing required Supabase environment variables: "
            + ", ".join(missing)
        )
    return (
        config["SUPABASE_URL"],
        config["SUPABASE_ANON_KEY"],
        config["SUPABASE_SERVICE_ROLE_KEY"],
    )


async def supabase_request(
    method: str,
    path: str,
    *,
    service_role: bool = False,
    access_token: str | None = None,
    params: dict[str, str] | None = None,
    json: Any = None,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    url, anon_key, service_key = _configuration()
    api_key = service_key if service_role else anon_key
    request_headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {access_token or api_key}",
    }
    request_headers.update(headers or {})

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.request(
            method,
            f"{url}{path}",
            headers=request_headers,
            params=params,
            json=json,
            content=content,
        )

    if response.is_error:
        try:
            body = response.json()
            message = str(body.get("msg") or body.get("message") or body.get("error_description") or body)
        except ValueError:
            message = response.text
        raise SupabaseError(response.status_code, message)

    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.content


async def auth_password_login(email: str, password: str) -> dict[str, Any]:
    return await supabase_request(
        "POST",
        "/auth/v1/token",
        params={"grant_type": "password"},
        json={"email": email, "password": password},
    )


async def auth_refresh(refresh_token: str) -> dict[str, Any]:
    return await supabase_request(
        "POST",
        "/auth/v1/token",
        params={"grant_type": "refresh_token"},
        json={"refresh_token": refresh_token},
    )


async def auth_get_user(access_token: str) -> dict[str, Any]:
    return await supabase_request(
        "GET", "/auth/v1/user", access_token=access_token
    )


async def get_public_user_role(email: str) -> str | None:
    rows = await supabase_request(
        "GET",
        "/rest/v1/users",
        service_role=True,
        params={
            "select": "role",
            "email": f"eq.{email.strip().lower()}",
            "limit": "1",
        },
    )
    if not isinstance(rows, list) or not rows:
        return None
    role = rows[0].get("role")
    return role if isinstance(role, str) else None


async def auth_logout(access_token: str) -> None:
    await supabase_request(
        "POST", "/auth/v1/logout", access_token=access_token
    )


async def auth_update_password(access_token: str, password: str) -> dict[str, Any]:
    return await supabase_request(
        "PUT",
        "/auth/v1/user",
        access_token=access_token,
        json={"password": password},
    )


async def auth_create_owner(email: str, password: str) -> dict[str, Any]:
    user = await supabase_request(
        "POST",
        "/auth/v1/admin/users",
        service_role=True,
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "app_metadata": {"role": "owner"},
        },
    )
    if not isinstance(user, dict) or not isinstance(user.get("id"), str):
        raise RuntimeError("Supabase Auth created the owner without returning a user id.")
    return user


async def upsert_public_user_role(user_id: str, email: str, role: str) -> None:
    await supabase_request(
        "POST",
        "/rest/v1/users",
        service_role=True,
        params={"on_conflict": "user_id"},
        headers={
            "Prefer": "resolution=merge-duplicates,return=minimal",
            "Content-Type": "application/json",
        },
        json={"user_id": user_id, "email": email, "role": role},
    )
