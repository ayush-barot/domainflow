import os
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from db import User, get_db

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
hasher = PasswordHasher()
dummy_hash = hasher.hash("not-a-real-user-password")
bearer = HTTPBearer(auto_error=False)

class PasswordChange(BaseModel):
    current_password: str = Field(min_length=12, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

def secret():
    value = os.environ.get("JWT_SECRET", "")
    if len(value.encode()) < 32:
        raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
    return value

def password_stamp(user):
    return hmac.new(secret().encode(), user.password_hash.encode(), hashlib.sha256).hexdigest()

def token(user):
    now = datetime.now(timezone.utc)
    return {"access_token": jwt.encode({"sub": str(user.id), "pwd": password_stamp(user), "iat": now, "exp": now + timedelta(minutes=30), "iss": "domainflow", "aud": "domainflow-api"}, secret(), algorithm="HS256"), "token_type": "bearer"}

@router.post("/register", status_code=201)
def register(body: Credentials, db: Session = Depends(get_db)):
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
    return token(user)

@router.post("/login")
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    try:
        valid = hasher.verify(user.password_hash if user else dummy_hash, body.password)
    except (VerificationError, InvalidHashError):
        valid = False
    if not user or not valid:
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    return token(user)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    try:
        if not credentials:
            raise ValueError()
        claims = jwt.decode(credentials.credentials, secret(), algorithms=["HS256"], issuer="domainflow", audience="domainflow-api", options={"require": ["sub", "exp", "iat"]})
        user = db.get(User, int(claims["sub"]))
        if not user or not isinstance(claims.get("pwd"), str) or not hmac.compare_digest(claims["pwd"], password_stamp(user)):
            raise ValueError()
        return user
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})

@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "is_admin": user.is_admin}


@router.post("/change-password")
def change_password(body: PasswordChange, user: User = Depends(current_user), db: Session = Depends(get_db)):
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
    locked.password_hash = hasher.hash(body.new_password)
    db.commit()
    db.refresh(locked)
    return token(locked)
