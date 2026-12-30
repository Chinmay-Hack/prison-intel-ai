"""Prisons that telephones belong to."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.deps import DbSession, require
from app.models import Facility, LiveFeedSession, SessionStatus, Telephone, User
from app.routers.alerts import officer_step
from app.schemas import FacilityChange, FacilityOut, FacilityRequest
from app.services import facilities, scope

router = APIRouter(prefix="/api/facilities", tags=["facilities"])

Viewer = Annotated[User, Depends(require(Permission.DASHBOARD_VIEW))]
Manager = Annotated[User, Depends(require(Permission.TELEPHONES_MANAGE))]


def _out(db: Session, user: User, *only: str) -> list[FacilityOut]:
    phones = (select(func.count()).where(Telephone.facility_id == Facility.id)
              .correlate(Facility).scalar_subquery())
    calls = (select(func.count()).select_from(LiveFeedSession).join(LiveFeedSession.telephone)
             .where(Telephone.facility_id == Facility.id,
                    LiveFeedSession.status == SessionStatus.ACTIVE)
             .correlate(Facility).scalar_subquery())
    statement = select(Facility, phones, calls).where(scope.facilities(user)).order_by(
        Facility.name)
    if only:
        statement = statement.where(Facility.code.in_(only))
    return [
        FacilityOut(code=f.code, name=f.name, place=f.place, is_demo=f.is_demo,
                    telephones=phone_count, active_calls=call_count)
        for f, phone_count, call_count in db.execute(statement)
    ]


@router.get("", response_model=list[FacilityOut])
def list_facilities(db: DbSession, user: Viewer):
    return _out(db, user)


@router.post("", response_model=FacilityOut, status_code=201)
def create(body: FacilityRequest, request: Request, db: DbSession, user: Manager):
    with officer_step(db, request, user, "facility", body.name):
        facility = facilities.create(db, request, user, body.name, body.place, body.is_demo)
    return _out(db, user, facility.code)[0]


@router.patch("/{code}", response_model=FacilityOut)
def change(code: str, body: FacilityChange, request: Request, db: DbSession, user: Manager):
    facility = db.scalar(select(Facility).where(Facility.code == code.upper()))
    if facility is None:
        raise HTTPException(404, "No facility has that ID.")
    changes = {key: value for key, value in body.model_dump(exclude_unset=True).items()
               if value is not None}
    with officer_step(db, request, user, "facility", facility.code):
        facilities.change(db, request, user, facility, changes)
    return _out(db, user, facility.code)[0]
