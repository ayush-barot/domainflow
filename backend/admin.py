from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from auth import current_user
from db import User, Domain, get_db

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])

def require_admin(user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    return user

@router.get("/stats")
def stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"users": db.scalar(select(func.count()).select_from(User)),
            "domains": db.scalar(select(func.count()).select_from(Domain)),
            "live_dns": 0}

@router.get("/users")
def users(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
          q: str = Query("", max_length=254), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(User).where(func.lower(User.email).contains(q.strip().lower(), autoescape=True)) if q.strip() else select(User)
    rows = db.scalars(query.order_by(User.id).offset(offset).limit(limit))
    return [{"id": u.id, "email": u.email, "is_admin": u.is_admin} for u in rows]

@router.get("/domains")
def domains(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
            q: str = Query("", max_length=254), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    query = select(Domain, User.email).join(User, Domain.owner_id == User.id)
    if q.strip():
        term = q.strip().lower()
        query = query.where(or_(func.lower(Domain.name).contains(term, autoescape=True), func.lower(User.email).contains(term, autoescape=True)))
    rows = db.execute(query.order_by(Domain.id).offset(offset).limit(limit))
    return [{"id": d.id, "name": d.name, "owner_id": d.owner_id, "owner_email": email, "created_at": d.created_at, "dns_active": False} for d, email in rows]
