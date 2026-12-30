"""Prisons. A telephone belongs to one, and always shows its current name."""

from fastapi import Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Facility, LiveFeedSession, Recording, Telephone, User
from app.services import audit
from app.services.reviews import Refused


def named(db: Session, name: str, is_demo: bool = False) -> Facility:
    """The facility with this name, created when it is new. Capitals make no difference."""
    name = " ".join(name.split())
    facility = db.scalar(select(Facility).where(func.lower(Facility.name) == name.lower()))
    if facility is None:
        facility = add(db, name, "", is_demo)
    return facility


def add(db: Session, name: str, place: str, is_demo: bool) -> Facility:
    last = db.scalar(select(func.max(Facility.id))) or 0
    facility = Facility(code=f"FAC-{last + 1:03d}", name=name, place=place, is_demo=is_demo)
    db.add(facility)
    db.flush()
    return facility


def link_records(db: Session) -> None:
    """Note the facility on records that lack it: from their telephone, else from its name."""
    for model in (Recording, LiveFeedSession):
        of_phone = (select(Telephone.facility_id).where(Telephone.id == model.telephone_id)
                    .scalar_subquery())
        db.execute(update(model).where(model.facility_id.is_(None), model.telephone_id.is_not(None))
                   .values(facility_id=of_phone), execution_options={"synchronize_session": False})
    by_name = select(Facility.id).where(Facility.name == Recording.facility).scalar_subquery()
    db.execute(
        update(Recording).where(Recording.facility_id.is_(None), Recording.telephone_id.is_(None),
                                Recording.facility != "")
        .values(facility_id=by_name), execution_options={"synchronize_session": False})


def create(
    db: Session, request: Request, user: User, name: str, place: str, is_demo: bool
) -> Facility:
    _refuse_taken(db, name)
    facility = add(db, name, place, is_demo)
    audit.record(db, request, "facility.created", user_id=user.id, entity_type="facility",
                 entity_id=facility.code, detail={"name": name})
    return facility


def _refuse_taken(db: Session, name: str, besides: int | None = None) -> None:
    taken = db.scalar(select(Facility).where(func.lower(Facility.name) == name.lower()))
    if taken and taken.id != besides:
        raise Refused(409, f"A facility named {taken.name} already exists.")


def change(db: Session, request: Request, user: User, facility: Facility, changes: dict) -> None:
    changed = {key: {"from": getattr(facility, key), "to": value}
               for key, value in changes.items() if getattr(facility, key) != value}
    if not changed:
        raise Refused(409, "Nothing was changed.")
    if "name" in changed:
        _refuse_taken(db, changes["name"], facility.id)
    for key, value in changes.items():
        setattr(facility, key, value)
    facility.updated_at = utcnow()
    db.execute(update(Telephone).where(Telephone.facility_id == facility.id)
               .values(prison=facility.name))
    audit.record(db, request, "facility.updated", user_id=user.id, entity_type="facility",
                 entity_id=facility.code, detail=changed)
