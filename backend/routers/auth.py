"""Owner auth: httpOnly-cookie sessions. Owner login button is the only public entry."""
import re
import secrets
import os
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from lib.db import db
from lib.security import hash_password, verify_password
from models.ops import LoginRequest, OwnerInfo, utcnow

router = APIRouter(tags=["auth"])

COOKIE_NAME = "harm_session"
SESSION_DAYS = 7


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


async def require_owner(harm_session: str | None = Cookie(default=None)) -> dict:
    """FastAPI dependency guarding every admin route. Raises 401 without a live session."""
    if not harm_session:
        raise HTTPException(status_code=401, detail="login required")
    session = await db.sessions.find_one({"token": harm_session})
    if not session:
        raise HTTPException(status_code=401, detail="invalid session")
    expires = session.get("expires_at")
    # motor returns naive UTC datetimes — normalise before comparing with aware now().
    if expires is not None and expires.tzinfo is None:
        from datetime import timezone

        expires = expires.replace(tzinfo=timezone.utc)
    if expires is None or expires < utcnow():
        raise HTTPException(status_code=401, detail="session expired")
    return {"username": session.get("username", ""), "role": "owner"}


@router.post("/auth/login", response_model=OwnerInfo)
async def login(input: LoginRequest, response: Response):
    username = input.username.strip()
    user = await db.users.find_one(
        {"username": {"$regex": f"^{re.escape(username)}$", "$options": "i"}}
    )
    if not user or not verify_password(input.password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = secrets.token_urlsafe(32)
    await db.sessions.insert_one(
        {
            "token": token,
            "username": user["username"],
            "expires_at": utcnow() + timedelta(days=SESSION_DAYS),
        }
    )
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=os.environ.get("APP_ENV", "").lower() == "production" or os.environ.get("VERCEL") == "1",
        samesite="none" if os.environ.get("VERCEL") == "1" else "lax",
        max_age=SESSION_DAYS * 86400,
        path="/",
    )
    return OwnerInfo(username=user["username"], role=user.get("role", "owner"))


@router.post("/auth/logout", status_code=204)
async def logout(response: Response, harm_session: str | None = Cookie(default=None)):
    if harm_session:
        await db.sessions.delete_one({"token": harm_session})
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        secure=os.environ.get("APP_ENV", "").lower() == "production" or os.environ.get("VERCEL") == "1",
        samesite="none" if os.environ.get("VERCEL") == "1" else "lax",
    )


@router.get("/auth/me", response_model=OwnerInfo)
async def me(owner: dict = Depends(require_owner)):
    return OwnerInfo(username=owner["username"], role=owner["role"])


@router.post("/auth/password")
async def change_password(
    input: PasswordChange,
    owner: dict = Depends(require_owner),
    harm_session: str | None = Cookie(default=None),
) -> dict[str, str]:
    user = await db.users.find_one({"username": owner["username"]})
    if not user or not verify_password(input.current_password, user.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Current password is incorrect")

    await db.users.update_one(
        {"username": owner["username"]},
        {"$set": {"password_hash": hash_password(input.new_password)}},
    )
    await db.sessions.delete_many(
        {"username": owner["username"], "token": {"$ne": harm_session}}
    )
    return {"message": "Password updated"}
