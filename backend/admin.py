import csv
from datetime import datetime, timedelta, timezone
import io
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from auth import current_user
from db import AbuseReport, AuditEvent, AuthSession, DNSRecord, Domain, User, get_db

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def require_admin(user: User = Depends(current_user)):
    if not user.is_admin:
        raise HTTPException(403, "Administrator access required")
    return user


class UserStatusUpdate(BaseModel):
    is_active: bool
    note: str = Field(min_length=3, max_length=500)


class DomainModerationUpdate(BaseModel):
    suspended: bool
    reason: str = Field(min_length=3, max_length=255)


@router.get("/stats")
def stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    active_users = db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))) or 0
    total_domains = db.scalar(select(func.count()).select_from(Domain)) or 0
    suspended_domains = db.scalar(select(func.count()).select_from(Domain).where(Domain.suspended.is_(True))) or 0
    open_reports = db.scalar(select(func.count()).select_from(AbuseReport).where(AbuseReport.status == "open")) or 0
    return {
        "users": total_users,
        "active_users": active_users,
        "suspended_users": total_users - active_users,
        "domains": total_domains,
        "suspended_domains": suspended_domains,
        "live_dns": 0,
        "open_reports": open_reports,
    }


@router.get("/users")
def users(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    q: str = Query("", max_length=254),
    role: Literal["all", "admin", "user"] = Query("all"),
    status: Literal["all", "active", "suspended"] = Query("all"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(User)
    if q.strip():
        term = q.strip().lower()
        query = query.where(
            or_(
                func.lower(User.email).contains(term, autoescape=True),
                func.lower(func.coalesce(User.display_name, "")).contains(term, autoescape=True),
            )
        )
    if role == "admin":
        query = query.where(User.is_admin.is_(True))
    elif role == "user":
        query = query.where(User.is_admin.is_(False))
    if status == "active":
        query = query.where(User.is_active.is_(True))
    elif status == "suspended":
        query = query.where(User.is_active.is_(False))

    rows = db.scalars(query.order_by(User.id).offset(offset).limit(limit))
    return [
        {
            "id": u.id,
            "email": u.email,
            "display_name": u.display_name,
            "is_admin": u.is_admin,
            "is_active": u.is_active,
            "email_verified": u.email_verified,
            "created_at": u.created_at,
        }
        for u in rows
    ]


@router.get("/users/{user_id}")
def user_detail(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found")
    owned_domains = list(db.scalars(select(Domain).where(Domain.owner_id == target.id).order_by(Domain.id)))
    now = datetime.now(timezone.utc)
    active_sessions = 0
    for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))):
        exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
        if exp > now:
            active_sessions += 1
    audits = list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.target == str(target.id), AuditEvent.action.startswith("user."))
            .order_by(AuditEvent.id.desc())
            .limit(10)
        )
    )
    return {
        "id": target.id,
        "email": target.email,
        "display_name": target.display_name,
        "is_admin": target.is_admin,
        "is_active": target.is_active,
        "email_verified": target.email_verified,
        "created_at": target.created_at,
        "active_sessions": active_sessions,
        "domains": [
            {
                "id": d.id,
                "name": d.name,
                "created_at": d.created_at,
                "suspended": d.suspended,
                "suspended_reason": d.suspended_reason,
            }
            for d in owned_domains
        ],
        "audit": [
            {
                "id": a.id,
                "actor_id": a.actor_id,
                "action": a.action,
                "note": a.note,
                "created_at": a.created_at,
            }
            for a in audits
        ],
    }


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: int,
    body: UserStatusUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    note = body.note.strip()
    if len(note) < 3:
        raise HTTPException(422, "Audit note must contain at least 3 characters")
    if user_id == admin.id and not body.is_active:
        raise HTTPException(409, "Cannot suspend your own administrator account")
    target = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if not target:
        raise HTTPException(404, "User not found")
    if target.is_admin and not body.is_active:
        other_active_admins = db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.is_admin.is_(True), User.is_active.is_(True), User.id != target.id)
        )
        if not other_active_admins:
            raise HTTPException(409, "Cannot suspend the last active administrator")

    now = datetime.now(timezone.utc)
    target.is_active = body.is_active
    if not body.is_active:
        target.session_version += 1
        for sess in db.scalars(select(AuthSession).where(AuthSession.user_id == target.id, AuthSession.revoked_at.is_(None))):
            sess.revoked_at = now
    db.add(
        AuditEvent(
            actor_id=admin.id,
            action="user.activated" if body.is_active else "user.suspended",
            target=str(target.id),
            note=note,
        )
    )
    db.commit()
    return {
        "id": target.id,
        "email": target.email,
        "is_admin": target.is_admin,
        "is_active": target.is_active,
    }


@router.get("/domains")
def domains(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    q: str = Query("", max_length=254),
    status: Literal["all", "active", "suspended"] = Query("all"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(Domain, User.email).join(User, Domain.owner_id == User.id)
    if q.strip():
        term = q.strip().lower()
        query = query.where(
            or_(
                func.lower(Domain.name).contains(term, autoescape=True),
                func.lower(User.email).contains(term, autoescape=True),
            )
        )
    if status == "active":
        query = query.where(Domain.suspended.is_(False))
    elif status == "suspended":
        query = query.where(Domain.suspended.is_(True))

    rows = db.execute(query.order_by(Domain.id).offset(offset).limit(limit))
    return [
        {
            "id": d.id,
            "name": d.name,
            "owner_id": d.owner_id,
            "owner_email": email,
            "created_at": d.created_at,
            "dns_active": False,
            "suspended": d.suspended,
            "suspended_reason": d.suspended_reason,
            "suspended_at": d.suspended_at,
        }
        for d, email in rows
    ]


@router.patch("/domains/{domain_id}/moderation")
def moderate_domain(
    domain_id: int,
    body: DomainModerationUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    reason = body.reason.strip()
    if len(reason) < 3:
        raise HTTPException(422, "Moderation reason must contain at least 3 characters")
    domain = db.scalar(select(Domain).where(Domain.id == domain_id).with_for_update())
    if not domain:
        raise HTTPException(404, "Domain not found")
    now = datetime.now(timezone.utc)
    domain.suspended = body.suspended
    domain.suspended_reason = reason if body.suspended else None
    domain.suspended_at = now if body.suspended else None
    db.add(
        AuditEvent(
            actor_id=admin.id,
            action="domain.suspended" if body.suspended else "domain.unsuspended",
            target=str(domain.id),
            note=reason,
        )
    )
    db.commit()
    return {
        "id": domain.id,
        "name": domain.name,
        "suspended": domain.suspended,
        "suspended_reason": domain.suspended_reason,
        "suspended_at": domain.suspended_at,
    }


@router.get("/analytics")
def analytics(days: int = Query(30, ge=7, le=90), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    cutoff = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)

    daily_counts: dict[str, int] = {}
    monthly_counts: dict[str, int] = {}
    for stamp in db.scalars(select(Domain.created_at)):
        if stamp is None:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        utc_dt = stamp.astimezone(timezone.utc)
        month_key = utc_dt.strftime("%Y-%m")
        monthly_counts[month_key] = monthly_counts.get(month_key, 0) + 1
        if utc_dt >= cutoff:
            day_key = utc_dt.date().isoformat()
            daily_counts[day_key] = daily_counts.get(day_key, 0) + 1

    series = [
        {"date": (start + timedelta(days=i)).isoformat(), "count": daily_counts.get((start + timedelta(days=i)).isoformat(), 0)}
        for i in range(days)
    ]
    monthly_series = [{"month": m, "count": monthly_counts[m]} for m in sorted(monthly_counts.keys())[-12:]]

    signup_counts: dict[str, int] = {}
    for stamp in db.scalars(select(User.created_at).where(User.created_at.is_not(None), User.created_at >= cutoff)):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        key = stamp.astimezone(timezone.utc).date().isoformat()
        signup_counts[key] = signup_counts.get(key, 0) + 1
    signup_series = [
        {"date": (start + timedelta(days=i)).isoformat(), "count": signup_counts.get((start + timedelta(days=i)).isoformat(), 0)}
        for i in range(days)
    ]
    unknown_signups = db.scalar(select(func.count()).select_from(User).where(User.created_at.is_(None))) or 0

    sync_error_rows = db.execute(
        select(DNSRecord, Domain.name)
        .join(Domain, DNSRecord.domain_id == Domain.id)
        .where(DNSRecord.sync_error.is_not(None))
        .order_by(DNSRecord.updated_at.desc())
        .limit(10)
    )

    return {
        "reservations": series,
        "monthly_reservations": monthly_series,
        "signups": signup_series,
        "unknown_signup_dates_count": unknown_signups,
        "pending_records": db.scalar(select(func.count()).select_from(DNSRecord).where(DNSRecord.dirty.is_(True), DNSRecord.deleted.is_(False))),
        "pending_deletions": db.scalar(select(func.count()).select_from(DNSRecord).where(DNSRecord.deleted.is_(True))),
        "sync_errors": db.scalar(select(func.count()).select_from(DNSRecord).where(DNSRecord.sync_error.is_not(None))),
        "recent_sync_errors": [
            {
                "record_id": r.id,
                "domain_id": r.domain_id,
                "domain_name": dname,
                "type": r.kind,
                "value": r.value,
                "sync_error": r.sync_error,
                "updated_at": r.updated_at,
            }
            for r, dname in sync_error_rows
        ],
        "open_reports": db.scalar(select(func.count()).select_from(AbuseReport).where(AbuseReport.status == "open")),
    }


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
        header = (
            ["ID", "Email", "Display name", "Administrator", "Active", "Email verified", "Created at"]
            if registry == "users"
            else ["ID", "Name", "Owner ID", "Owner email", "Reserved at", "Suspended", "DNS active"]
        )
        writer.writerow(header)
        yield buffer.getvalue()
        query = (
            select(User.id, User.email, User.display_name, User.is_admin, User.is_active, User.email_verified, User.created_at).order_by(User.id)
            if registry == "users"
            else select(Domain.id, Domain.name, Domain.owner_id, User.email, Domain.created_at, Domain.suspended)
            .join(User, Domain.owner_id == User.id)
            .order_by(Domain.id)
        )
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

    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="nexora-{registry}.csv"', "Cache-Control": "no-store"},
    )
