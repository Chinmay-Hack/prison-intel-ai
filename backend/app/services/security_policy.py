"""Sign-in limits an administrator can change. Until then the values of backend/.env apply."""

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import utcnow
from app.models import AppSetting, User
from app.services import audit

KEY = "security"
# Smallest and largest value of each, so a mistake can neither lock everybody out nor open the door.
LIMITS = {
    "session_hours": (1, 24), "session_idle_minutes": (5, 480),
    "max_failed_logins": (3, 10), "lockout_minutes": (1, 120),
}


def current(db: Session) -> dict[str, int]:
    stored = db.get(AppSetting, KEY)
    settings = get_settings()
    return {name: getattr(settings, name) for name in LIMITS} | (stored.value if stored else {})


def save(db: Session, request: Request, user: User, key: str, before: dict, value: dict) -> None:
    """Stores one setting and what it was before. The caller commits."""
    stored = db.get(AppSetting, key)
    if stored is None:
        stored = AppSetting(key=key)
        db.add(stored)
    stored.value, stored.updated_by_id, stored.updated_at = value, user.id, utcnow()
    changed = {name: {"from": before.get(name), "to": new}
               for name, new in value.items() if before.get(name) != new}
    audit.record(db, request, f"settings.{key}_changed", user_id=user.id, entity_type="setting",
                 entity_id=key, detail=changed)
