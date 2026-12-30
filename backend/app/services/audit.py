"""Audit trail helper. The caller commits, so the entry lands with the change it describes.

Without a request, the entry is something the system did by itself.

Entries can be added but never changed or deleted: the database refuses it.
"""

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def record(
    db: Session,
    request: Request | None,
    action: str,
    *,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    detail: dict | None = None,
    success: bool = True,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail or {},
            success=success,
            ip_address=client_ip(request) if request else None,
        )
    )
