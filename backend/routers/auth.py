"""Supabase Auth email/password login and owner-only authorization."""

import logging
import os

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from lib.supabase_client import (
    SupabaseError,
    auth_get_user,
    auth_logout,
    auth_password_login,
    auth_refresh,
    auth_update_password,
    get_public_user_role,
)
from models.ops import LoginRequest, OwnerInfo

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)

ACCESS_COOKIE = "harm_session"
REFRESH_COOKIE = "harm_refresh"
REFRESH_DAYS = 30


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


def _set_auth_cookies(response: Response, session: dict) -> None:
    secure = os.environ.get("VERCEL") == "1" or os.environ.get("APP_ENV") == "production"
    response.set_cookie(
        ACCESS_COOKIE,
        session["access_token"],
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=max(60, int(session.get("expires_in", 3600))),
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        session["refresh_token"],
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=REFRESH_DAYS * 86400,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    secure = os.environ.get("VERCEL") == "1" or os.environ.get("APP_ENV") == "production"
    for name in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(
            name, path="/", secure=secure, httponly=True, samesite="lax"
        )


async def _admin_info(user: dict) -> OwnerInfo:
    email = str(user.get("email") or "").strip().lower()
    if not email:
        logger.warning("Supabase Auth user was denied admin access because email is missing.")
        raise HTTPException(status_code=403, detail="super_admin access required")
    try:
        role = await get_public_user_role(email)
    except SupabaseError as exc:
        logger.exception(
            "public.users role lookup failed with Supabase HTTP %s: %s",
            exc.status_code,
            exc,
        )
        detail = f"public.users role lookup failed (Supabase HTTP {exc.status_code}): {exc}"
        raise HTTPException(
            status_code=503, detail=detail[:400]
        ) from exc
    except (RuntimeError, httpx.HTTPError) as exc:
        logger.exception("Could not verify the admin role in public.users: %s", exc)
        error = str(exc).strip() or type(exc).__name__
        raise HTTPException(
            status_code=503, detail=f"public.users role lookup failed: {error[:300]}"
        ) from exc
    if role != "super_admin":
        logger.warning(
            "Admin sign-in denied: public.users has no matching user or role is not super_admin (role=%r).",
            role,
        )
        raise HTTPException(status_code=403, detail="super_admin access required")
    logger.info("public.users role check passed for super_admin.")
    return OwnerInfo(email=email, role=role)


async def require_owner(
    response: Response,
    harm_session: str | None = Cookie(default=None),
    harm_refresh: str | None = Cookie(default=None),
) -> dict:
    if not harm_session and not harm_refresh:
        raise HTTPException(status_code=401, detail="login required")

    if harm_session:
        try:
            user = await auth_get_user(harm_session)
            owner = await _admin_info(user)
            return {"id": user["id"], "email": owner.email, "role": owner.role}
        except SupabaseError as exc:
            if exc.status_code not in {401, 403}:
                raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc

    if not harm_refresh:
        raise HTTPException(status_code=401, detail="session expired")
    try:
        session = await auth_refresh(harm_refresh)
        user = session.get("user") or await auth_get_user(session["access_token"])
        owner = await _admin_info(user)
    except SupabaseError as exc:
        if exc.status_code in {400, 401, 403, 422}:
            raise HTTPException(status_code=401, detail="session expired") from exc
        raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc
    _set_auth_cookies(response, session)
    return {"id": user["id"], "email": owner.email, "role": owner.role}


@router.post("/auth/login", response_model=OwnerInfo)
async def login(input: LoginRequest, response: Response):
    try:
        session = await auth_password_login(input.email, input.password)
    except SupabaseError as exc:
        if exc.status_code in {400, 401, 422}:
            logger.info(
                "Supabase Auth rejected an admin sign-in (HTTP %s): %s",
                exc.status_code,
                exc,
            )
            raise HTTPException(status_code=401, detail="Invalid email or password") from exc
        logger.error(
            "Supabase Auth returned HTTP %s during admin sign-in: %s",
            exc.status_code,
            exc,
        )
        raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc
    except (RuntimeError, httpx.HTTPError) as exc:
        logger.exception(
            "Admin sign-in could not reach or configure Supabase Auth: %s", exc
        )
        raise HTTPException(
            status_code=503, detail="Admin sign-in service unavailable"
        ) from exc
    user = session.get("user") or {}
    logger.info("Supabase Auth accepted login; checking public.users role.")
    owner = await _admin_info(user)
    _set_auth_cookies(response, session)
    logger.info("Supabase Auth super_admin sign-in succeeded.")
    return owner


@router.post("/auth/logout", status_code=204)
async def logout(
    response: Response,
    harm_session: str | None = Cookie(default=None),
    harm_refresh: str | None = Cookie(default=None),
):
    access_token = harm_session
    if not access_token and harm_refresh:
        try:
            session = await auth_refresh(harm_refresh)
            access_token = session.get("access_token")
        except SupabaseError as exc:
            if exc.status_code not in {400, 401, 403, 422}:
                raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc
    if access_token:
        try:
            await auth_logout(access_token)
        except SupabaseError as exc:
            if exc.status_code not in {401, 403}:
                raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc
    _clear_auth_cookies(response)


@router.get("/auth/me", response_model=OwnerInfo)
async def me(owner: dict = Depends(require_owner)):
    return OwnerInfo(email=owner["email"], role=owner["role"])


@router.post("/auth/password")
async def change_password(
    input: PasswordChange,
    owner: dict = Depends(require_owner),
) -> dict[str, str]:
    try:
        session = await auth_password_login(owner["email"], input.current_password)
        await auth_update_password(session["access_token"], input.new_password)
    except SupabaseError as exc:
        if exc.status_code in {400, 401, 422}:
            raise HTTPException(status_code=401, detail="Current password is incorrect") from exc
        raise HTTPException(status_code=502, detail="Supabase Auth unavailable") from exc
    return {"message": "Password updated"}
