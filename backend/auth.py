import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Protocol

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db import AuthSession, AuthToken, User, get_db

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
hasher = PasswordHasher()
dummy_hash = hasher.hash("not-a-real-user-password")
bearer = HTTPBearer(auto_error=False)

REFRESH_COOKIE_NAME = "nexora_refresh"
ACCESS_TTL_MINUTES = 30
REFRESH_TTL_DAYS = 7
VERIFY_TOKEN_TTL_HOURS = 24
RESET_TOKEN_TTL_MINUTES = 30


class EmailDeliveryAdapter(Protocol):
    mode: str

    def send_verification(self, recipient: str, raw_token: str) -> None:
        ...

    def send_password_reset(self, recipient: str, raw_token: str) -> None:
        ...


class DisabledEmailAdapter:
    """Default email adapter when no external mail provider is configured."""

    mode = "disabled"

    def send_verification(self, recipient: str, raw_token: str) -> None:
        # No email provider is configured; never claim real email delivery.
        return None

    def send_password_reset(self, recipient: str, raw_token: str) -> None:
        return None


def get_email_adapter() -> EmailDeliveryAdapter:
    return DisabledEmailAdapter()


def as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def digest_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=12, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)


class TokenConfirm(BaseModel):
    token: str = Field(min_length=16, max_length=256)


class ForgotPasswordBody(BaseModel):
    email: EmailStr


class ResetPasswordBody(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


def secret():
    value = os.environ.get("JWT_SECRET", "")
    if len(value.encode()) < 32:
        raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
    return value


def password_stamp(user):
    return hmac.new(secret().encode(), user.password_hash.encode(), hashlib.sha256).hexdigest()


def encode_access_token(user: User, session_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user.id),
        "pwd": password_stamp(user),
        "sv": user.session_version,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TTL_MINUTES),
        "iss": "domainflow",
        "aud": "domainflow-api",
    }
    if session_id:
        claims["sid"] = session_id
    return jwt.encode(claims, secret(), algorithm="HS256")


def token(user, session_id: str | None = None):
    return {
        "access_token": encode_access_token(user, session_id=session_id),
        "token_type": "bearer",
    }


def _cookie_secure(request: Request | None) -> bool:
    if os.getenv("DOMAINFLOW_PUBLIC_MODE") == "true":
        return True
    if request is not None and request.url.scheme == "https":
        return True
    return False


def set_refresh_cookie(response: Response, raw_refresh: str, request: Request | None) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        path="/api/v1/auth",
        max_age=REFRESH_TTL_DAYS * 24 * 3600,
    )


def clear_refresh_cookie(response: Response, request: Request | None) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(request),
        path="/api/v1/auth",
    )


def create_session_response(db: Session, user: User, request: Request, response: Response) -> dict:
    now = datetime.now(timezone.utc)
    session_id = secrets.token_hex(16)
    raw_refresh = secrets.token_urlsafe(32)
    ua = (request.headers.get("user-agent") or "")[:200] or None
    db.add(
        AuthSession(
            user_id=user.id,
            session_id=session_id,
            refresh_hash=digest_token(raw_refresh),
            expires_at=now + timedelta(days=REFRESH_TTL_DAYS),
            user_agent=ua,
            created_at=now,
            last_seen_at=now,
        )
    )
    db.commit()
    set_refresh_cookie(response, raw_refresh, request)
    payload = token(user, session_id=session_id)
    payload["session_id"] = session_id
    return payload


def serialize_me(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "is_admin": user.is_admin,
        "display_name": user.display_name,
        "email_verified": user.email_verified,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    if os.getenv("DOMAINFLOW_PUBLIC_MODE") == "true":
        raise HTTPException(403, "Registration is closed during private staging")
    secret()
    user = User(email=str(body.email).lower(), password_hash=hasher.hash(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account could not be registered")
    db.refresh(user)
    return create_session_response(db, user, request, response)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    try:
        valid = hasher.verify(user.password_hash if user else dummy_hash, body.password)
    except (VerificationError, InvalidHashError):
        valid = False
    if not user or not valid:
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    if not user.is_active:
        raise HTTPException(403, "Account is suspended")
    return create_session_response(db, user, request, response)


def decode_claims(raw_token: str) -> dict:
    return jwt.decode(
        raw_token,
        secret(),
        algorithms=["HS256"],
        issuer="domainflow",
        audience="domainflow-api",
        options={"require": ["sub", "exp", "iat"]},
    )


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    try:
        if not credentials:
            raise ValueError()
        claims = decode_claims(credentials.credentials)
        user = db.get(User, int(claims["sub"]))
        if (
            not user
            or not user.is_active
            or not isinstance(claims.get("pwd"), str)
            or not hmac.compare_digest(claims["pwd"], password_stamp(user))
        ):
            raise ValueError()
        if "sv" in claims and claims["sv"] != user.session_version:
            raise ValueError()
        sid = claims.get("sid")
        if sid is not None:
            sess = db.scalar(select(AuthSession).where(AuthSession.session_id == sid, AuthSession.user_id == user.id))
            now = datetime.now(timezone.utc)
            if not sess or sess.revoked_at is not None or as_utc(sess.expires_at) <= now:
                raise ValueError()
        return user
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})


def current_session_id(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str | None:
    if not credentials:
        return None
    try:
        return decode_claims(credentials.credentials).get("sid")
    except jwt.InvalidTokenError:
        return None


@router.post("/refresh")
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(401, "No active session", headers={"WWW-Authenticate": "Bearer"})
    now = datetime.now(timezone.utc)
    sess = db.scalar(select(AuthSession).where(AuthSession.refresh_hash == digest_token(raw_refresh)).with_for_update())
    if not sess or sess.revoked_at is not None or as_utc(sess.expires_at) <= now:
        clear_refresh_cookie(response, request)
        raise HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    user = db.get(User, sess.user_id)
    if not user or not user.is_active:
        sess.revoked_at = now
        db.commit()
        clear_refresh_cookie(response, request)
        raise HTTPException(401, "Account unavailable", headers={"WWW-Authenticate": "Bearer"})
    new_refresh = secrets.token_urlsafe(32)
    sess.refresh_hash = digest_token(new_refresh)
    sess.last_seen_at = now
    db.commit()
    set_refresh_cookie(response, new_refresh, request)
    payload = token(user, session_id=sess.session_id)
    payload["session_id"] = sess.session_id
    return payload


@router.post("/logout")
def logout_session(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    revoked = False
    if credentials:
        try:
            claims = decode_claims(credentials.credentials)
            sid = claims.get("sid")
            if sid:
                sess = db.scalar(select(AuthSession).where(AuthSession.session_id == sid, AuthSession.user_id == int(claims["sub"])))
                if sess and sess.revoked_at is None:
                    sess.revoked_at = now
                    revoked = True
        except (jwt.InvalidTokenError, ValueError, TypeError):
            pass
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_refresh:
        sess = db.scalar(select(AuthSession).where(AuthSession.refresh_hash == digest_token(raw_refresh)))
        if sess and sess.revoked_at is None:
            sess.revoked_at = now
            revoked = True
    if revoked:
        db.commit()
    clear_refresh_cookie(response, request)
    return {"status": "signed_out"}


@router.post("/logout-all")
def logout_all_sessions(
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    locked = db.scalar(select(User).where(User.id == user.id).with_for_update())
    locked.session_version += 1
    for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))):
        sess.revoked_at = now
    from workspace_events import record_user_event
    record_user_event(
        db,
        user.id,
        "security",
        "security.password_reset",
        user.email,
        "Password reset via recovery token; previous sessions invalidated",
        notify_title="Password reset",
        notify_message="Your password was reset and all previous sessions were revoked.",
    )
    db.commit()
    clear_refresh_cookie(response, request)
    return {"status": "all_sessions_revoked"}


@router.get("/sessions")
def list_sessions(
    user: User = Depends(current_user),
    sid: str | None = Depends(current_session_id),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .order_by(AuthSession.last_seen_at.desc(), AuthSession.id.desc())
    )
    active = [s for s in rows if as_utc(s.expires_at) > now]
    return [
        {
            "session_id": s.session_id,
            "user_agent": s.user_agent,
            "created_at": s.created_at,
            "last_seen_at": s.last_seen_at,
            "expires_at": s.expires_at,
            "current": s.session_id == sid,
        }
        for s in active
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sess = db.scalar(select(AuthSession).where(AuthSession.session_id == session_id, AuthSession.user_id == user.id))
    if not sess or sess.revoked_at is not None:
        raise HTTPException(404, "Session not found")
    sess.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=204)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return serialize_me(user)


@router.patch("/profile")
def update_profile(body: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    locked = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if body.display_name is not None:
        cleaned = body.display_name.strip()
        locked.display_name = cleaned or None
    db.commit()
    db.refresh(locked)
    return serialize_me(locked)


@router.post("/change-password")
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    # Serialize password changes and recheck the latest stored hash.
    locked = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    try:
        valid = hasher.verify(locked.password_hash, body.current_password)
    except (VerificationError, InvalidHashError):
        valid = False
    if not valid:
        raise HTTPException(401, "Current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(422, "Choose a different password")
    now = datetime.now(timezone.utc)
    locked.password_hash = hasher.hash(body.new_password)
    locked.session_version += 1
    for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == locked.id, AuthSession.revoked_at.is_(None))):
        sess.revoked_at = now
    from workspace_events import record_user_event
    record_user_event(
        db,
        locked.id,
        "security",
        "security.password_changed",
        locked.email,
        "Account password updated; previous sessions invalidated",
        notify_title="Password changed",
        notify_message="Your account password was changed and previous sessions were revoked.",
    )
    db.flush()
    return create_session_response(db, locked, request, response)


def _issue_auth_token(db: Session, user: User, purpose: str, ttl: timedelta) -> str:
    now = datetime.now(timezone.utc)
    for existing in db.scalars(
        select(AuthToken).where(AuthToken.user_id == user.id, AuthToken.purpose == purpose, AuthToken.used_at.is_(None))
    ):
        existing.used_at = now
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=digest_token(raw),
            expires_at=now + ttl,
        )
    )
    db.commit()
    return raw


@router.post("/verify-email/request")
def request_email_verification(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.email_verified:
        return {"status": "already_verified", "email_verified": True, "delivery": "none"}
    raw = _issue_auth_token(db, user, "verify_email", timedelta(hours=VERIFY_TOKEN_TTL_HOURS))
    adapter = get_email_adapter()
    adapter.send_verification(user.email, raw)
    return {
        "status": "prepared",
        "email_verified": False,
        "delivery": adapter.mode,
        "message": (
            "Verification token prepared; outbound email delivery is disabled in this preview."
            if adapter.mode == "disabled"
            else "Verification instructions sent."
        ),
    }


@router.post("/verify-email/confirm")
def confirm_email_verification(body: TokenConfirm, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    row = db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == digest_token(body.token.strip()), AuthToken.purpose == "verify_email")
        .with_for_update()
    )
    if not row or row.used_at is not None or as_utc(row.expires_at) <= now:
        raise HTTPException(400, "Invalid or expired verification token")
    user = db.get(User, row.user_id)
    if not user or not user.is_active:
        raise HTTPException(400, "Account unavailable")
    row.used_at = now
    user.email_verified = True
    user.email_verified_at = now
    from workspace_events import record_user_event
    record_user_event(
        db,
        user.id,
        "security",
        "security.email_verified",
        user.email,
        "Account email address verified",
        notify_title="Email verified",
        notify_message="Your email address has been verified.",
    )
    db.commit()
    return {"status": "verified", "email_verified": True}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordBody, db: Session = Depends(get_db)):
    adapter = get_email_adapter()
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if user and user.is_active:
        raw = _issue_auth_token(db, user, "reset_password", timedelta(minutes=RESET_TOKEN_TTL_MINUTES))
        adapter.send_password_reset(user.email, raw)
    return {
        "status": "accepted",
        "delivery": adapter.mode,
        "message": (
            "If an active account exists, recovery instructions were prepared. Outbound email delivery is disabled in this preview."
            if adapter.mode == "disabled"
            else "If an active account exists, recovery instructions have been sent."
        ),
    }


@router.post("/reset-password")
def reset_password(body: ResetPasswordBody, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    row = db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == digest_token(body.token.strip()), AuthToken.purpose == "reset_password")
        .with_for_update()
    )
    if not row or row.used_at is not None or as_utc(row.expires_at) <= now:
        raise HTTPException(400, "Invalid or expired password reset token")
    user = db.scalar(select(User).where(User.id == row.user_id).with_for_update())
    if not user or not user.is_active:
        raise HTTPException(400, "Account unavailable")
    row.used_at = now
    user.password_hash = hasher.hash(body.new_password)
    user.session_version += 1
    for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))):
        sess.revoked_at = now
    from workspace_events import record_user_event
    record_user_event(
        db,
        user.id,
        "security",
        "security.password_reset",
        user.email,
        "Password reset via recovery token; previous sessions invalidated",
        notify_title="Password reset",
        notify_message="Your password was reset and all previous sessions were revoked.",
    )
    db.commit()
    return {"status": "password_reset"}
