"""Read the audit trail. There is deliberately no way to change it through the API."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import contains_eager

from app.core.permissions import Permission
from app.deps import DbSession, require
from app.models import AuditLog, User
from app.schemas import AuditEntry, AuditPage

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=AuditPage)
def read_audit_trail(
    db: DbSession,
    _: Annotated[User, Depends(require(Permission.AUDIT_VIEW))],
    area: Literal["alert", "incident", "live", "recording", "auth", "telephone", "report", "settings",
                  "profile", "user", "facility", "finding", "access"] | None = None,
    q: Annotated[str, Query(max_length=120)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    statement = select(AuditLog).outerjoin(AuditLog.user)
    if area:
        statement = statement.where(AuditLog.action.startswith(area, autoescape=True))
    if term := q.strip():
        fields = (AuditLog.entity_id, AuditLog.action, User.full_name, User.username)
        statement = statement.where(or_(*(f.icontains(term, autoescape=True) for f in fields)))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    entries = db.scalars(
        statement.options(contains_eager(AuditLog.user))
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    return AuditPage(
        items=[
            AuditEntry(
                id=entry.id, created_at=entry.created_at,
                user=entry.user.full_name if entry.user else None,
                username=entry.user.username if entry.user else None,
                action=entry.action, entity_type=entry.entity_type, entity_id=entry.entity_id,
                detail=entry.detail, success=entry.success, ip_address=entry.ip_address,
            )
            for entry in entries
        ],
        total=total or 0, page=page, page_size=page_size,
    )
