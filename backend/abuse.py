from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from admin import require_admin
from auth import current_user
from db import AbuseReport, AuditEvent, Domain, User, get_db
from domains import normalize

router = APIRouter(prefix="/api/v1", tags=["abuse"])


class ReportBody(BaseModel):
    name: str = Field(max_length=63)
    reason: str = Field(min_length=10, max_length=1000)


class ReviewBody(BaseModel):
    status: Literal["reviewed", "dismissed"]
    note: str = Field(min_length=3, max_length=500)


def serialize(row):
    return {
        "id": row.id,
        "name": row.name,
        "reason": row.reason,
        "status": row.status,
        "created_at": row.created_at,
    }


@router.post("/abuse/reports", status_code=201)
def report(body: ReportBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    name = normalize(body.name)
    # Serialize submissions by reporter to enforce quotas across workers.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    if not db.scalar(select(Domain.id).where(Domain.name == name)):
        raise HTTPException(404, "Domain not found")
    reason = body.reason.strip()
    if len(reason) < 10:
        raise HTTPException(422, "Provide at least 10 non-padding characters")
    pending = select(AbuseReport.id).where(AbuseReport.reporter_id == user.id, AbuseReport.status == "open")
    if db.scalar(pending.where(AbuseReport.name == name).limit(1)) is not None:
        raise HTTPException(409, "You already have an open report for this name")
    count = db.scalar(select(func.count()).select_from(AbuseReport).where(AbuseReport.reporter_id == user.id, AbuseReport.status == "open"))
    if count >= 10:
        raise HTTPException(429, "Ten open reports per account limit reached")
    row = AbuseReport(name=name, reason=reason, reporter_id=user.id, status="open")
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "status": row.status}


@router.get("/admin/reports")
def reports(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: Literal["all", "open", "reviewed", "dismissed"] = Query("all"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(AbuseReport)
    if status != "all":
        query = query.where(AbuseReport.status == status)
    return [serialize(r) for r in db.scalars(query.order_by(AbuseReport.id.desc()).offset(offset).limit(limit))]


@router.patch("/admin/reports/{report_id}")
def review(report_id: int, body: ReviewBody, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    row = db.scalar(select(AbuseReport).where(AbuseReport.id == report_id).with_for_update())
    if row is None:
        raise HTTPException(404, "Report not found")
    if row.status != "open":
        raise HTTPException(409, "Report already reviewed")
    row.status = body.status
    db.add(AuditEvent(actor_id=admin.id, action="report." + body.status, target=str(row.id), note=body.note))
    db.commit()
    return serialize(row)


@router.get("/admin/audit")
def audit(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    action: str = Query("", max_length=64),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = select(AuditEvent, User.email).join(User, AuditEvent.actor_id == User.id)
    if action.strip():
        query = query.where(func.lower(AuditEvent.action).contains(action.strip().lower(), autoescape=True))
    rows = db.execute(query.order_by(AuditEvent.id.desc()).offset(offset).limit(limit))
    return [
        {
            "id": r.id,
            "actor_id": r.actor_id,
            "actor_email": actor_email,
            "action": r.action,
            "target": r.target,
            "note": r.note,
            "created_at": r.created_at,
        }
        for r, actor_email in rows
    ]
