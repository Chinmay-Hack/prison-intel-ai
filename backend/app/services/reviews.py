"""What officers may do with an alert, and the history each step leaves behind.

    pending -> acknowledged -> resolved
        \\__________\\-> escalated -> resolved     (the superintendent decides and closes it)
    resolved -> pending                            (reopened)

A finding is the officer's own conclusion. It is stored apart from the automatic observation,
and an alert cannot be resolved without one. Monitoring officers do the daily review. The
superintendent assigns work and decides what was escalated, but does not do the officers' review. Nothing here runs without a signed-in person.
"""

from enum import StrEnum

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.db import hold, utcnow
from app.deps import can
from app.models import (
    ActionType, Alert, AlertAssignment, AlertStatus, Incident, IncidentAction, IncidentStatus,
    OfficerFinding, OfficerRemark, User, Verdict,
)
from app.services import audit, scope


class Step(StrEnum):
    ACKNOWLEDGE = "acknowledge"
    ASSIGN = "assign"
    REMARK = "remark"
    REVIEW = "review"
    ESCALATE = "escalate"
    RESOLVE = "resolve"
    REOPEN = "reopen"


class Refused(Exception):
    """A step that is not allowed: 403 for this person, 409 for this record's current state."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def is_senior(user: User) -> bool:
    return can(user, Permission.ALERTS_ASSIGN)


def is_first_line(user: User) -> bool:
    return can(user, Permission.ALERTS_RESPOND)


def check(alert: Alert, user: User, step: Step) -> None:
    """Raise Refused unless this user may take this step on this alert now."""
    if not can(user, Permission.ALERTS_REVIEW):
        raise Refused(403, "Your role cannot act on alerts.")
    senior, status = is_senior(user), alert.status

    if step == Step.REMARK:
        return
    if step == Step.REOPEN:
        if status != AlertStatus.RESOLVED:
            raise Refused(409, "Only a resolved alert can be reopened.")
        if not senior and alert.incident and alert.incident.status == IncidentStatus.RESOLVED:
            raise Refused(403, "This alert belongs to a closed incident. The superintendent "
                               "decides whether it is opened again.")
        return
    if status == AlertStatus.RESOLVED:
        raise Refused(409, "This alert is resolved. Reopen it to make changes.")

    if step == Step.ASSIGN:
        if alert.assigned_to_id is not None and not senior:
            raise Refused(403, "Only the superintendent can reassign an alert.")
        return
    if step == Step.ESCALATE:
        # Any monitoring officer may raise the alarm, whoever the alert is assigned to.
        if not is_first_line(user):
            raise Refused(403, "Monitoring officers escalate alerts to the superintendent.")
        if status == AlertStatus.ESCALATED:
            raise Refused(409, "This alert is already escalated.")
        return

    if senior and (step == Step.ACKNOWLEDGE or status != AlertStatus.ESCALATED):
        raise Refused(403, "Monitoring officers review this alert. The superintendent assigns it, "
                           "and decides once it is escalated.")
    if step == Step.ACKNOWLEDGE and status != AlertStatus.PENDING:
        raise Refused(409, "This alert has already been acknowledged.")
    if step in (Step.REVIEW, Step.RESOLVE) and status == AlertStatus.PENDING:
        raise Refused(409, "Acknowledge this alert first.")
    if step == Step.RESOLVE and status == AlertStatus.ESCALATED and not senior:
        raise Refused(403, "The superintendent must resolve an escalated alert.")
    if alert.assigned_to_id not in (None, user.id) and not senior:
        raise Refused(403, f"This alert is assigned to {alert.assigned_to.full_name}.")


def allowed_steps(alert: Alert, user: User) -> list[Step]:
    """The screen shows exactly these, so it can never offer something the API refuses."""

    def allowed(step: Step) -> bool:
        try:
            check(alert, user, step)
        except Refused:
            return False
        return True

    return [step for step in Step if allowed(step)]


def log(
    db: Session, request: Request, alert: Alert, actor: User, action: ActionType,
    *, note: str | None = None, to_status: AlertStatus | None = None, detail: dict | None = None,
) -> None:
    """One officer action: the alert's own history, its status, and the audit trail."""
    now = utcnow()
    moved = {"from": alert.status.value, "to": to_status.value} if to_status else {}
    db.add(IncidentAction(
        alert_id=alert.id, actor_id=actor.id, action=action, note=note, created_at=now,
        from_status=moved.get("from"), to_status=moved.get("to"),
    ))
    audit.record(
        db, request, f"alert.{action.value}", user_id=actor.id,
        entity_type="alert", entity_id=alert.code, detail={**moved, **(detail or {})},
    )
    if to_status:
        alert.status = to_status
    alert.updated_at = now


def acknowledge(db: Session, request: Request, alert: Alert, actor: User) -> None:
    check(alert, actor, Step.ACKNOWLEDGE)
    log(db, request, alert, actor, ActionType.ACKNOWLEDGED, to_status=AlertStatus.ACKNOWLEDGED)


def assign(db: Session, request: Request, alert: Alert, actor: User, officer: User) -> None:
    check(alert, actor, Step.ASSIGN)
    if officer.id != actor.id and not is_senior(actor):
        raise Refused(403, "You can assign an alert to yourself. The superintendent assigns others.")
    if not scope.covers(officer, alert.recording.facility_id):
        raise Refused(422, f"{officer.full_name} does not work in the facility of this alert.")
    if officer.id == alert.assigned_to_id:
        raise Refused(409, f"This alert is already assigned to {officer.full_name}.")
    previous = alert.assigned_to.full_name if alert.assigned_to else None
    alert.assigned_to = officer
    db.add(AlertAssignment(
        alert_id=alert.id, officer_id=officer.id, assigned_by_id=actor.id, created_at=utcnow()
    ))
    note = f"Assigned to {officer.full_name}" + (f", was {previous}" if previous else "")
    log(db, request, alert, actor, ActionType.ASSIGNED, note=note,
        detail={"officer": officer.username})


def add_remark(db: Session, request: Request, alert: Alert, actor: User, body: str) -> None:
    check(alert, actor, Step.REMARK)
    db.add(OfficerRemark(alert_id=alert.id, author_id=actor.id, body=body, created_at=utcnow()))
    log(db, request, alert, actor, ActionType.REMARK_ADDED)


def escalate(db: Session, request: Request, alert: Alert, actor: User, reason: str) -> None:
    check(alert, actor, Step.ESCALATE)
    log(db, request, alert, actor, ActionType.ESCALATED, note=reason,
        to_status=AlertStatus.ESCALATED)


def record_finding(
    db: Session, request: Request, alert: Alert, actor: User, verdict: Verdict, note: str
) -> None:
    check(alert, actor, Step.REVIEW)
    db.add(OfficerFinding(
        alert_id=alert.id, officer_id=actor.id, verdict=verdict, note=note, created_at=utcnow()
    ))
    alert.verdict = verdict
    log(db, request, alert, actor, ActionType.REVIEWED, note=note,
        detail={"finding": verdict.value})


def resolve(db: Session, request: Request, alert: Alert, actor: User, note: str) -> None:
    check(alert, actor, Step.RESOLVE)
    if alert.verdict is None:
        raise Refused(409, "Record your finding before resolving this alert.")
    log(db, request, alert, actor, ActionType.RESOLVED, note=note, to_status=AlertStatus.RESOLVED)
    alert.resolved_at = alert.updated_at


def reopen(db: Session, request: Request, alert: Alert, actor: User, reason: str) -> None:
    from app.services import incidents

    check(alert, actor, Step.REOPEN)
    log(db, request, alert, actor, ActionType.REOPENED, note=reason, to_status=AlertStatus.PENDING)
    # The earlier finding stays in the history, but the alert needs a fresh one.
    alert.verdict = alert.resolved_at = None
    if incident := alert.incident:
        hold(db, Incident, [incident.code])
        db.refresh(incident)
        why = f"{alert.code} was reopened: {reason}"
        if incident.status == IncidentStatus.RESOLVED:
            # An incident cannot stay closed while one of its alerts is open again.
            incidents.reopen(db, request, incident, actor, why)
        elif incident.closure_requested_at:
            incidents.continue_work(db, request, incident, actor, why)
