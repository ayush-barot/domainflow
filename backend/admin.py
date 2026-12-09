from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from auth import current_user
from db import User, Domain, DNSRecord, AbuseReport, get_db
from datetime import datetime, timedelta, timezone
import csv
import io
from fastapi.responses import StreamingResponse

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


@router.get("/analytics")
def analytics(days: int = Query(30, ge=7, le=90), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days-1)
    cutoff = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    counts = {}
    for stamp in db.scalars(select(Domain.created_at).where(Domain.created_at >= cutoff)):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        key = stamp.astimezone(timezone.utc).date().isoformat()
        counts[key] = counts.get(key, 0) + 1
    series = [{"date": (start + timedelta(days=i)).isoformat(), "count": counts.get((start + timedelta(days=i)).isoformat(), 0)} for i in range(days)]
    return {"reservations": series, "pending_records": db.scalar(select(func.count()).select_from(DNSRecord).where(DNSRecord.dirty.is_(True), DNSRecord.deleted.is_(False))),
            "pending_deletions": db.scalar(select(func.count()).select_from(DNSRecord).where(DNSRecord.deleted.is_(True))),
            "open_reports": db.scalar(select(func.count()).select_from(AbuseReport).where(AbuseReport.status == "open"))}

def csv_cell(value):
    value = str(value if value is not None else "")
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value

@router.get("/export/{registry}")
def export_registry(registry: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if registry not in ("users", "domains"):
        raise HTTPException(404, "Unknown registry")
    def generate():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        header = ["ID", "Email", "Administrator"] if registry == "users" else ["ID", "Name", "Owner ID", "Owner email", "Reserved at", "DNS active"]
        writer.writerow(header)
        yield buffer.getvalue()
        query = select(User.id, User.email, User.is_admin).order_by(User.id) if registry == "users" else select(Domain.id, Domain.name, Domain.owner_id, User.email, Domain.created_at).join(User, Domain.owner_id == User.id).order_by(Domain.id)
        # A separate session stays open for the duration of the response.
        from sqlalchemy.orm import Session as ExportSession
        with ExportSession(bind=db.get_bind()) as session:
            for row in session.execute(query.execution_options(yield_per=250)):
                buffer.seek(0)
                buffer.truncate(0)
                values = list(row)
                if registry == "domains":
                    values.append(False)
                writer.writerow([csv_cell(v) for v in values])
                yield buffer.getvalue()
    return StreamingResponse(generate(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="nexora-{registry}.csv"', "Cache-Control": "no-store"})
