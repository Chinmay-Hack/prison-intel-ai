"""Command-center figures and recent officer activity."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.core.permissions import Permission
from app.deps import DbSession, Filters, can, require
from app.models import ActionType, IncidentAction, IncidentEvent, LiveFeedSession, User
from app.schemas import (
    ActivityItem, AdminDashboard, AnalystDashboard, DashboardOverview, OfficerDashboard,
    SuperintendentDashboard,
)
from app.services import role_dashboards, scope
from app.services.analytics import build_overview

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

Viewer = Annotated[User, Depends(require(Permission.ALERTS_VIEW))]
# Each role dashboard needs the permission its figures are about.
Admin = Annotated[User, Depends(require(Permission.USERS_MANAGE, Permission.AUDIT_VIEW))]
Reviewer = Annotated[User, Depends(require(Permission.ALERTS_REVIEW))]
Senior = Annotated[User, Depends(require(Permission.ALERTS_ASSIGN))]
Officer = Annotated[User, Depends(require(Permission.ALERTS_RESPOND))]
Analyst = Annotated[User, Depends(require(Permission.ANALYSIS_RUN))]


@router.get("/admin", response_model=AdminDashboard)
def admin_dashboard(db: DbSession, user: Admin):
    """Accounts, setup and security events. Nothing about conversations."""
    return role_dashboards.admin(db, user)


@router.get("/superintendent", response_model=SuperintendentDashboard)
def superintendent_dashboard(db: DbSession, user: Senior):
    """What is open in each facility and what waits for a decision."""
    return role_dashboards.superintendent(db, user)


@router.get("/officer", response_model=OfficerDashboard)
def officer_dashboard(db: DbSession, user: Officer):
    """The officer's own work."""
    return role_dashboards.officer(db, user)


@router.get("/analyst", response_model=AnalystDashboard)
def analyst_dashboard(db: DbSession, user: Analyst):
    """What there is to search, and the analyst's own findings."""
    return role_dashboards.analyst(db, user)


@router.get("/overview", response_model=DashboardOverview)
def overview(db: DbSession, _: Viewer, filters: Filters):
    return build_overview(db, filters)


@router.get("/activity", response_model=list[ActivityItem])
def activity(db: DbSession, user: Reviewer, limit: Annotated[int, Query(ge=1, le=50)] = 8):
    """Latest officer actions on alerts, incidents and live sessions. Officers see their own.

    The dashboard filters do not apply.
    """
    everyone = can(user, Permission.ALERTS_ASSIGN)

    def by(column):
        return column.is_not(None) if everyone else column == user.id

    # Remarks and incident titles can describe a conversation, so they follow the transcript rule.
    show_text = can(user, Permission.TRANSCRIPTS_VIEW)
    on_alerts = db.scalars(
        select(IncidentAction)
        .where(
            by(IncidentAction.actor_id), IncidentAction.alert.has(scope.alerts(user)),
            # The incident's own history already says which alerts were linked.
            IncidentAction.action.not_in((ActionType.LINKED, ActionType.UNLINKED)),
        )
        .options(joinedload(IncidentAction.alert), joinedload(IncidentAction.actor))
        .order_by(IncidentAction.created_at.desc(), IncidentAction.id.desc()).limit(limit)
    )
    on_incidents = db.scalars(
        select(IncidentEvent)
        .where(by(IncidentEvent.actor_id), IncidentEvent.incident.has(scope.incidents(user)))
        .options(joinedload(IncidentEvent.incident), joinedload(IncidentEvent.actor))
        .order_by(IncidentEvent.created_at.desc(), IncidentEvent.id.desc()).limit(limit)
    )
    items = [
        ActivityItem(
            id=item.id, record="alert", code=item.alert.code, action=item.action.value,
            actor=item.actor.full_name, category=item.alert.category,
            note=item.note if show_text else None,
            created_at=item.created_at, is_demo=item.alert.is_demo,
        )
        for item in on_alerts
    ] + [
        ActivityItem(
            id=item.id, record="incident", code=item.incident.code, action=item.event.value,
            actor=item.actor.full_name, title=item.incident.title if show_text else None,
            note=item.note if show_text else None,
            created_at=item.created_at, is_demo=item.incident.is_demo,
        )
        for item in on_incidents
    ]
    items += [
        ActivityItem(
            id=item.id, record="live", code=item.code, action="started",
            actor=item.started_by.full_name, title=item.name if show_text else None, note=None,
            created_at=item.started_at, is_demo=item.is_demo,
        )
        for item in db.scalars(
            select(LiveFeedSession).where(by(LiveFeedSession.started_by_id), scope.sessions(user))
            .options(joinedload(LiveFeedSession.started_by))
            .order_by(LiveFeedSession.started_at.desc()).limit(limit)
        )
    ]
    return sorted(items, key=lambda item: item.created_at, reverse=True)[:limit]
