"""Incidents group related alerts. Officers open, work on and close them; nothing is automatic.

    open -> in_progress -> closure requested -> resolved -> in_progress (reopened)
                 ^------------------'  (returned for further investigation)

Officers investigate and ask for closure. Only a superintendent closes, returns or reopens.
"""

import uuid
from collections.abc import Sequence
from enum import StrEnum

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.db import utcnow
from app.deps import can
from app.models import (
    ActionType, Alert, AlertStatus, Incident, IncidentEvent, IncidentEventType, IncidentStatus,
    User,
)
from app.services import audit, reviews, scope
from app.services.reviews import Refused, is_senior


class IncidentStep(StrEnum):
    LINK = "link"
    UNLINK = "unlink"
    ASSIGN = "assign"
    REMARK = "remark"
    START = "start"
    REQUEST_CLOSURE = "request_closure"
    RETURN = "return"
    RESOLVE = "resolve"
    REOPEN = "reopen"


def check(incident: Incident, user: User, step: IncidentStep) -> None:
    """Raise Refused unless this user may take this step on this incident now."""
    if not can(user, Permission.ALERTS_REVIEW):
        raise Refused(403, "Your role cannot act on incidents.")
    status = incident.status
    if step == IncidentStep.REMARK:
        return
    senior, waiting = is_senior(user), incident.closure_requested_at is not None
    if step in (IncidentStep.RESOLVE, IncidentStep.RETURN, IncidentStep.REOPEN) and not senior:
        raise Refused(403, "The superintendent decides about closing an incident.")
    if step == IncidentStep.REOPEN:
        if status != IncidentStatus.RESOLVED:
            raise Refused(409, "Only a resolved incident can be reopened.")
        return
    if status == IncidentStatus.RESOLVED:
        raise Refused(409, "This incident is resolved. Reopen it to make changes.")
    if step == IncidentStep.ASSIGN:
        if not senior:
            raise Refused(403, "Only the superintendent can change the responsible officers.")
        return
    if step in (IncidentStep.RESOLVE, IncidentStep.RETURN):
        if not waiting:
            raise Refused(409, "No officer has asked to close this incident yet.")
        return
    # Everything below is the investigation itself.
    if user.id not in {officer.id for officer in incident.officers}:
        raise Refused(403, "Only an officer responsible for this incident can do this.")
    if waiting:
        raise Refused(409, "This incident is waiting for the superintendent's decision.")
    if step == IncidentStep.START and status != IncidentStatus.OPEN:
        raise Refused(409, "Work on this incident has already started.")
    if step == IncidentStep.REQUEST_CLOSURE and status != IncidentStatus.IN_PROGRESS:
        raise Refused(409, "Start work on this incident before asking to close it.")


def allowed_steps(incident: Incident, user: User) -> list[IncidentStep]:
    def allowed(step: IncidentStep) -> bool:
        try:
            check(incident, user, step)
        except Refused:
            return False
        return True

    return [step for step in IncidentStep if allowed(step)]


def _log(
    db: Session, request: Request, incident: Incident, actor: User, event: IncidentEventType,
    *, note: str | None = None, to_status: IncidentStatus | None = None,
    alert: Alert | None = None, detail: dict | None = None,
) -> None:
    now = utcnow()
    moved = {"from": incident.status.value, "to": to_status.value} if to_status else {}
    db.add(IncidentEvent(
        incident_id=incident.id, actor_id=actor.id, event=event, note=note, created_at=now,
        alert_id=alert.id if alert else None,
        from_status=moved.get("from"), to_status=moved.get("to"),
    ))
    audit.record(
        db, request, f"incident.{event.value}", user_id=actor.id,
        entity_type="incident", entity_id=incident.code,
        detail={**moved, **({"alert": alert.code} if alert else {}), **(detail or {})},
    )
    if to_status:
        incident.status = to_status
    incident.updated_at = now


def _attach(
    db: Session, request: Request, incident: Incident, actor: User, alerts: Sequence[Alert]
) -> None:
    for alert in alerts:
        if alert.incident_id is not None:
            where = "this incident" if alert.incident_id == incident.id else alert.incident.code
            raise Refused(409, f"{alert.code} already belongs to {where}.")
        if alert.is_demo != incident.is_demo:
            raise Refused(409, "Demo data and real records cannot share an incident.")
    for alert in alerts:
        alert.incident = incident
        _log(db, request, incident, actor, IncidentEventType.ALERT_LINKED, alert=alert)
        reviews.log(db, request, alert, actor, ActionType.LINKED,
                    note=f"Linked to {incident.code}", detail={"incident": incident.code})


def create(
    db: Session, request: Request, actor: User, title: str, description: str,
    alerts: Sequence[Alert],
) -> Incident:
    if not can(actor, Permission.ALERTS_RESPOND):
        raise Refused(403, "Your role cannot create incidents.")
    now = utcnow()
    incident = Incident(
        code=uuid.uuid4().hex,  # replaced below, once the database has given it a number
        title=title, description=description, status=IncidentStatus.OPEN,
        created_by_id=actor.id, created_at=now, updated_at=now, is_demo=alerts[0].is_demo,
    )
    # The person opening it and whoever already holds its alerts start out responsible.
    responsible = {actor.id: actor}
    responsible |= {alert.assigned_to.id: alert.assigned_to for alert in alerts if alert.assigned_to}
    incident.officers = list(responsible.values())
    db.add(incident)
    db.flush()
    incident.code = f"INC-{now.year}-{incident.id:04d}"
    _log(db, request, incident, actor, IncidentEventType.CREATED,
         detail={"officers": sorted(officer.username for officer in incident.officers)})
    _attach(db, request, incident, actor, alerts)
    return incident


def link(
    db: Session, request: Request, incident: Incident, actor: User, alerts: Sequence[Alert]
) -> None:
    check(incident, actor, IncidentStep.LINK)
    _attach(db, request, incident, actor, alerts)


def unlink(
    db: Session, request: Request, incident: Incident, actor: User, alert: Alert, reason: str
) -> None:
    check(incident, actor, IncidentStep.UNLINK)
    if alert.incident_id != incident.id:
        raise Refused(409, f"{alert.code} is not linked to this incident.")
    if len(incident.alerts) == 1:
        raise Refused(409, "An incident needs at least one alert. Link another one first.")
    alert.incident = None
    _log(db, request, incident, actor, IncidentEventType.ALERT_UNLINKED, alert=alert, note=reason)
    reviews.log(db, request, alert, actor, ActionType.UNLINKED,
                note=f"Unlinked from {incident.code}: {reason}", detail={"incident": incident.code})


def set_officers(
    db: Session, request: Request, incident: Incident, actor: User, officers: Sequence[User]
) -> None:
    check(incident, actor, IncidentStep.ASSIGN)
    before, after = ({o.id: o for o in group} for group in (incident.officers, officers))
    added_people = [after[key] for key in after.keys() - before.keys()]
    added = [after[key].full_name for key in after.keys() - before.keys()]
    removed = [before[key].full_name for key in before.keys() - after.keys()]
    if not added and not removed:
        raise Refused(409, "These officers are already responsible.")
    for officer in added_people:
        if not all(scope.covers(officer, alert.recording.facility_id) for alert in incident.alerts):
            raise Refused(422, f"{officer.full_name} does not work in the facility of this incident.")
    incident.officers = list(officers)
    parts = [f"Added {', '.join(sorted(added))}"] if added else []
    parts += [f"Removed {', '.join(sorted(removed))}"] if removed else []
    _log(db, request, incident, actor, IncidentEventType.OFFICERS_CHANGED, note=". ".join(parts),
         detail={"officers": sorted(officer.username for officer in officers)})


def add_remark(
    db: Session, request: Request, incident: Incident, actor: User, body: str
) -> None:
    check(incident, actor, IncidentStep.REMARK)
    _log(db, request, incident, actor, IncidentEventType.REMARK_ADDED, note=body)


def start(db: Session, request: Request, incident: Incident, actor: User) -> None:
    check(incident, actor, IncidentStep.START)
    _log(db, request, incident, actor, IncidentEventType.STARTED,
         to_status=IncidentStatus.IN_PROGRESS)


def _need_resolved_alerts(incident: Incident) -> None:
    waiting = [a.code for a in incident.alerts if a.status != AlertStatus.RESOLVED]
    if waiting:
        raise Refused(409, f"Resolve every linked alert first. Still open: {', '.join(waiting)}.")


def request_closure(
    db: Session, request: Request, incident: Incident, actor: User, note: str
) -> None:
    check(incident, actor, IncidentStep.REQUEST_CLOSURE)
    _need_resolved_alerts(incident)
    _log(db, request, incident, actor, IncidentEventType.CLOSURE_REQUESTED, note=note)
    incident.closure_requested_at = incident.updated_at


def send_back(
    db: Session, request: Request, incident: Incident, actor: User, reason: str
) -> None:
    """The superintendent asks for further investigation."""
    check(incident, actor, IncidentStep.RETURN)
    continue_work(db, request, incident, actor, reason)


def continue_work(
    db: Session, request: Request, incident: Incident, actor: User, reason: str
) -> None:
    _log(db, request, incident, actor, IncidentEventType.RETURNED, note=reason)
    incident.closure_requested_at = None


def resolve(db: Session, request: Request, incident: Incident, actor: User, note: str) -> None:
    """The superintendent approves the closure an officer asked for."""
    check(incident, actor, IncidentStep.RESOLVE)
    _need_resolved_alerts(incident)
    _log(db, request, incident, actor, IncidentEventType.RESOLVED, note=note,
         to_status=IncidentStatus.RESOLVED)
    incident.resolved_at = incident.updated_at
    incident.closure_requested_at = None


def reopen(db: Session, request: Request, incident: Incident, actor: User, reason: str) -> None:
    check(incident, actor, IncidentStep.REOPEN)
    incident.closure_requested_at = None
    _log(db, request, incident, actor, IncidentEventType.REOPENED, note=reason,
         to_status=IncidentStatus.IN_PROGRESS)
    incident.resolved_at = None
