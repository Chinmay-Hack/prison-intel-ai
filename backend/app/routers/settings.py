"""Settings an administrator can change, and how the app is set up. Never shows a secret."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.config import get_settings
from app.core.permissions import Permission
from app.deps import DbSession, require
from app.models import AppSetting, User
from app.schemas import CategoriesRequest, RetentionOut, RetentionRequest, SecurityRequest, SettingsOut
from app.services import analysis, category_policy, retention, security_policy

router = APIRouter(prefix="/api/settings", tags=["settings"])

Admin = Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]


def _out(db: DbSession) -> SettingsOut:
    settings, policy = get_settings(), retention.current(db)
    stored = db.get(AppSetting, retention.KEY)
    return SettingsOut(
        retention=RetentionOut(
            **policy, due_now=retention.count_due(db, policy["days"]),
            changed_by=stored.updated_by.full_name if stored and stored.updated_by else None,
            changed_at=stored.updated_at if stored else None,
        ),
        speech_model=settings.whisper_model, analysis_model=analysis.model_name(),
        analysis_is_local=analysis.provider() != "claude",
        max_live_sessions=settings.max_live_sessions, max_live_minutes=settings.max_live_minutes,
        max_upload_mb=settings.max_upload_mb, max_audio_minutes=settings.max_audio_minutes,
        security=security_policy.current(db), categories=category_policy.current(db),
        encryption="AES-256-GCM",
    )


@router.get("", response_model=SettingsOut)
def read_settings(db: DbSession, _: Admin):
    return _out(db)


@router.get("/retention/preview")
def preview(db: DbSession, _: Admin, days: Annotated[int, Query(ge=30, le=3650)]) -> dict[str, int]:
    """How many conversations this rule would delete right now."""
    return {"due": retention.count_due(db, days)}


@router.post("/retention", response_model=SettingsOut)
def change_retention(body: RetentionRequest, request: Request, db: DbSession, user: Admin):
    """Saves the rule. The next hourly check, or /retention/run, applies it."""
    retention.change(db, request, user, body.enabled, body.days)
    db.commit()
    return _out(db)


@router.post("/security", response_model=SettingsOut)
def change_security(body: SecurityRequest, request: Request, db: DbSession, user: Admin):
    """Sign-in limits. Session length counts from the next sign-in, the rest at once."""
    security_policy.save(db, request, user, security_policy.KEY, security_policy.current(db),
                         body.model_dump())
    db.commit()
    return _out(db)


@router.post("/categories", response_model=SettingsOut)
def change_categories(body: CategoriesRequest, request: Request, db: DbSession, user: Admin):
    """The lowest priority of each category, for alerts raised from now on."""
    before = category_policy.current(db)
    security_policy.save(db, request, user, category_policy.KEY, before,
                         before | {c.value: p.value for c, p in body.lowest.items()})
    db.commit()
    return _out(db)


@router.post("/retention/run")
def run_retention(request: Request, db: DbSession, user: Admin) -> dict[str, int]:
    return {"deleted": retention.run(db, request, user)}
