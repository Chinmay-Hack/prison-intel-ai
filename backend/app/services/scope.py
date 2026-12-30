"""Which records a user may reach: only those of their facilities.

Every query that returns or changes operational records uses one of these conditions, so a record
elsewhere behaves as if it did not exist. Records without a known facility are only for people who
work in all of them.
"""

from fastapi import HTTPException, Request
from sqlalchemy import ColumnElement, and_, false, or_, select, true
from sqlalchemy.orm import Session

from app.core.permissions import ADMINISTRATOR, Permission, permissions_for
from app.models import (
    Alert, AnalystFinding, Facility, Incident, LiveFeedSession, Recording, SessionStatus, Telephone,
    User,
)
from app.services import audit


def facility_ids(user: User) -> set[int] | None:
    """None means every facility. Administrators set the facilities up, so they see them all."""
    if user.role.name == ADMINISTRATOR or user.all_facilities:
        return None
    return {facility.id for facility in user.facilities}


def _within(user: User, column) -> ColumnElement[bool]:
    ids = facility_ids(user)
    if ids is None:
        return true()
    return column.in_(ids) if ids else false()


def covers(user: User, facility_id: int | None) -> bool:
    ids = facility_ids(user)
    return ids is None or facility_id in ids


def facilities(user: User) -> ColumnElement[bool]:
    return _within(user, Facility.id)


def telephones(user: User) -> ColumnElement[bool]:
    return _within(user, Telephone.facility_id)


def sessions(user: User) -> ColumnElement[bool]:
    return _within(user, LiveFeedSession.facility_id)


def _sees_live(user: User) -> bool:
    return Permission.LIVE_VIEW in permissions_for(user.role.name)


def recordings(user: User) -> ColumnElement[bool]:
    within = _within(user, Recording.facility_id)
    if _sees_live(user):
        return within
    # A call becomes a stored conversation once it is over.
    return and_(within, ~Recording.live_session.has(LiveFeedSession.status == SessionStatus.ACTIVE))


def alerts(user: User) -> ColumnElement[bool]:
    if facility_ids(user) is None and _sees_live(user):
        return true()
    return Alert.recording.has(recordings(user))


def incidents(user: User) -> ColumnElement[bool]:
    """Only when every linked alert is visible too. Officers see the incidents they work on."""
    rules = [true()]
    if facility_ids(user) is not None or not _sees_live(user):
        rules.append(~Incident.alerts.any(~alerts(user)))
    if Permission.ALERTS_RESPOND in permissions_for(user.role.name):
        rules.append(or_(
            Incident.created_by_id == user.id, Incident.officers.any(User.id == user.id),
            Incident.alerts.any(Alert.assigned_to_id == user.id),
        ))
    return and_(*rules)


def findings(user: User) -> ColumnElement[bool]:
    """The analyst who wrote it, the person it is for, and superintendents of that facility."""
    if Permission.ALERTS_ASSIGN in permissions_for(user.role.name):
        return _within(user, AnalystFinding.facility_id)
    return and_(
        _within(user, AnalystFinding.facility_id),
        or_(AnalystFinding.author_id == user.id, AnalystFinding.recipient_id == user.id),
    )


RULES = {
    Alert: ("alert", alerts), Incident: ("incident", incidents),
    Recording: ("recording", recordings), LiveFeedSession: ("session", sessions),
    Telephone: ("telephone", telephones), Facility: ("facility", facilities),
    AnalystFinding: ("finding", findings),
}


def of(model, user: User) -> ColumnElement[bool]:
    return RULES[model][1](user)


def not_found(db: Session, request: Request | None, user: User, model, codes) -> HTTPException:
    """The same answer for a record that is not theirs and one that does not exist.

    An attempt to reach somebody else's record is written down.
    """
    name = RULES[model][0]
    codes = sorted(codes)
    hidden = db.scalars(select(model.code).where(model.code.in_(codes))).all()
    db.rollback()
    for code in hidden:
        audit.record(db, request, "access.refused", user_id=user.id, entity_type=name,
                     entity_id=code, detail={"reason": "outside this user's work"}, success=False)
    db.commit()
    if name == "telephone":
        return HTTPException(404, "No telephone has that station ID.")
    return HTTPException(404, f"No {name} has the ID {', '.join(codes)}."
                         if len(codes) > 1 else f"No {name} has that ID.")


def find(db: Session, request: Request | None, user: User, model, code: str, *options):
    """One record this user may reach. Anything else is a 404."""
    record = db.scalar(
        select(model).where(model.code == code, of(model, user)).options(*options)
        .execution_options(populate_existing=True)
    )
    if record is None:
        raise not_found(db, request, user, model, [code])
    return record
