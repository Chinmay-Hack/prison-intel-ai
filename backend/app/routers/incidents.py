"""Incidents: open one from alerts, link more, and carry it through to resolution."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.permissions import Permission
from app.db import hold
from app.deps import DbSession, require
from app.models import Alert, AlertStatus, Incident, IncidentEvent, IncidentStatus, Priority, User
from app.routers.alerts import (
    ROW_OPTIONS, alerts_for_change, officer_step, reviewing_officer, row_fields,
)
from app.schemas import (
    AlertRow, IncidentDetail, IncidentEventOut, IncidentPage, IncidentRequest, IncidentRow,
    LinkRequest, OfficerOut, OfficersRequest, ReasonRequest, RemarkRequest, ResolveRequest,
)
from app.services import audit, incidents, scope
from app.services.analytics import PRIORITY_RANK

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

# Titles and remarks can describe conversations, so reading needs access to transcripts too.
Viewer = Annotated[User, Depends(require(Permission.ALERTS_VIEW, Permission.TRANSCRIPTS_VIEW))]
Reviewer = Annotated[User, Depends(require(Permission.ALERTS_REVIEW))]
Opener = Annotated[User, Depends(require(Permission.ALERTS_RESPOND))]

URGENCY = (
    select(func.max(PRIORITY_RANK)).where(Alert.incident_id == Incident.id)
    .correlate(Incident).scalar_subquery()
)
SORTS = {
    "updated": (Incident.updated_at.desc(), Incident.id.desc()),
    "newest": (Incident.created_at.desc(), Incident.id.desc()),
    "priority": (URGENCY.desc(), Incident.updated_at.desc(), Incident.id.desc()),
}


def _row_fields(incident: Incident) -> dict:
    ranks = list(Priority)
    return {
        "code": incident.code, "title": incident.title, "status": incident.status,
        "priority": max((alert.priority for alert in incident.alerts), key=ranks.index),
        "alert_count": len(incident.alerts),
        "open_alerts": sum(a.status != AlertStatus.RESOLVED for a in incident.alerts),
        "officers": [
            OfficerOut(id=o.id, full_name=o.full_name, role_label=o.role.label)
            for o in incident.officers
        ],
        "created_by": incident.created_by.full_name,
        "created_at": incident.created_at, "updated_at": incident.updated_at,
        "closure_requested_at": incident.closure_requested_at, "is_demo": incident.is_demo,
    }


@router.get("", response_model=IncidentPage)
def list_incidents(
    db: DbSession,
    user: Viewer,
    status: IncidentStatus | None = None,
    q: Annotated[str, Query(max_length=120)] = "",
    mine: bool = False,
    awaiting: Annotated[bool, Query(description="Only those waiting for closure approval")] = False,
    sort: Literal["updated", "newest", "priority"] = "updated",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
):
    statement = select(Incident).where(scope.incidents(user))
    if awaiting:
        statement = statement.where(Incident.closure_requested_at.is_not(None))
    if mine:
        statement = statement.where(Incident.officers.any(User.id == user.id))
    if term := q.strip():
        statement = statement.where(or_(
            Incident.code.icontains(term, autoescape=True),
            Incident.title.icontains(term, autoescape=True),
            Incident.alerts.any(Alert.code.icontains(term, autoescape=True)),
        ))
    counts = dict(db.execute(
        statement.with_only_columns(Incident.status, func.count()).group_by(Incident.status)
    ).all())
    if status:
        statement = statement.where(Incident.status == status)
    found = db.scalars(
        statement.options(
            joinedload(Incident.created_by), selectinload(Incident.alerts),
            selectinload(Incident.officers),
        )
        .order_by(*SORTS[sort]).offset((page - 1) * page_size).limit(page_size)
    )
    return IncidentPage(
        items=[IncidentRow(**_row_fields(incident)) for incident in found],
        total=counts.get(status, 0) if status else sum(counts.values()),
        status_counts={item: counts.get(item, 0) for item in IncidentStatus},
        page=page, page_size=page_size,
    )


def _detail(db: Session, request: Request, code: str, user: User) -> IncidentDetail:
    incident = scope.find(
        db, request, user, Incident, code,
        joinedload(Incident.created_by), selectinload(Incident.officers),
        selectinload(Incident.alerts).options(*ROW_OPTIONS),
        selectinload(Incident.events).options(
            joinedload(IncidentEvent.actor), joinedload(IncidentEvent.alert)
        ),
    )
    return IncidentDetail(
        **_row_fields(incident),
        description=incident.description, resolved_at=incident.resolved_at,
        alerts=[AlertRow(**row_fields(alert, show_text=True)) for alert in incident.alerts],
        events=[
            IncidentEventOut(
                id=item.id, event=item.event, actor=item.actor.full_name,
                actor_role=item.actor.role.label,
                alert_code=item.alert.code if item.alert else None,
                from_status=item.from_status, to_status=item.to_status, note=item.note,
                created_at=item.created_at,
            )
            for item in incident.events
        ],
        allowed_steps=incidents.allowed_steps(incident, user),
    )


def _alert_codes(code: str):
    return select(Alert.code).join(Alert.incident).where(Incident.code == code)


def _for_change(db: Session, request: Request, user: User, code: str) -> Incident:
    hold(db, Incident, [code])
    return scope.find(db, request, user, Incident, code)


@router.post("", response_model=IncidentDetail, status_code=201)
def create_incident(body: IncidentRequest, request: Request, db: DbSession, user: Opener):
    alerts = alerts_for_change(db, request, user, body.alert_codes)
    with officer_step(db, request, user, "incident", "new"):
        incident = incidents.create(db, request, user, body.title, body.description, alerts)
    return _detail(db, request, incident.code, user)


@router.get("/{code}", response_model=IncidentDetail)
def get_incident(code: str, request: Request, db: DbSession, user: Viewer):
    detail = _detail(db, request, code, user)
    audit.record(db, request, "incident.viewed", user_id=user.id,
                 entity_type="incident", entity_id=code)
    db.commit()
    return detail


@router.post("/{code}/alerts", response_model=IncidentDetail)
def link_alerts(code: str, body: LinkRequest, request: Request, db: DbSession, user: Reviewer):
    alerts = alerts_for_change(db, request, user, body.alert_codes)
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.link(db, request, incident, user, alerts)
    return _detail(db, request, code, user)


@router.post("/{code}/alerts/{alert_code}/unlink", response_model=IncidentDetail)
def unlink_alert(
    code: str, alert_code: str, body: ReasonRequest, request: Request, db: DbSession, user: Reviewer
):
    [alert] = alerts_for_change(db, request, user, [alert_code])
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.unlink(db, request, incident, user, alert, body.reason)
    return _detail(db, request, code, user)


@router.post("/{code}/officers", response_model=IncidentDetail)
def set_officers(code: str, body: OfficersRequest, request: Request, db: DbSession, user: Reviewer):
    incident = _for_change(db, request, user, code)
    present = {officer.id: officer for officer in incident.officers}
    officers = [present.get(number) or reviewing_officer(db, number)
                for number in dict.fromkeys(body.officer_ids)]
    with officer_step(db, request, user, "incident", code):
        incidents.set_officers(db, request, incident, user, officers)
    return _detail(db, request, code, user)


@router.post("/{code}/remarks", response_model=IncidentDetail)
def add_remark(code: str, body: RemarkRequest, request: Request, db: DbSession, user: Reviewer):
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.add_remark(db, request, incident, user, body.body)
    return _detail(db, request, code, user)


@router.post("/{code}/start", response_model=IncidentDetail)
def start(code: str, request: Request, db: DbSession, user: Reviewer):
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.start(db, request, incident, user)
    return _detail(db, request, code, user)


@router.post("/{code}/closure", response_model=IncidentDetail)
def request_closure(
    code: str, body: ResolveRequest, request: Request, db: DbSession, user: Reviewer
):
    """An officer reports the result and asks the superintendent to close the incident."""
    hold(db, Alert, db.scalars(_alert_codes(code)))
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.request_closure(db, request, incident, user, body.note)
    return _detail(db, request, code, user)


@router.post("/{code}/return", response_model=IncidentDetail)
def send_back(code: str, body: ReasonRequest, request: Request, db: DbSession, user: Reviewer):
    """The superintendent asks for further investigation."""
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.send_back(db, request, incident, user, body.reason)
    return _detail(db, request, code, user)


@router.post("/{code}/resolve", response_model=IncidentDetail)
def resolve(code: str, body: ResolveRequest, request: Request, db: DbSession, user: Reviewer):
    """The superintendent approves the closure."""
    # Its alerts are held too, so none can be reopened while the incident is being closed.
    hold(db, Alert, db.scalars(_alert_codes(code)))
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.resolve(db, request, incident, user, body.note)
    return _detail(db, request, code, user)


@router.post("/{code}/reopen", response_model=IncidentDetail)
def reopen(code: str, body: ReasonRequest, request: Request, db: DbSession, user: Reviewer):
    incident = _for_change(db, request, user, code)
    with officer_step(db, request, user, "incident", code):
        incidents.reopen(db, request, incident, user, body.reason)
    return _detail(db, request, code, user)
