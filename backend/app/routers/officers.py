"""People who can be given alerts and incidents, with what they already have open."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, or_, select

from app.core.permissions import Permission, roles_with
from app.deps import DbSession, can, require
from app.models import (
    Alert, AlertStatus, Incident, IncidentStatus, Role, User, incident_officers,
)
from app.schemas import OfficerWorkload
from app.services import scope

router = APIRouter(prefix="/api/officers", tags=["officers"])

@router.get("", response_model=list[OfficerWorkload])
def list_officers(db: DbSession, user: Annotated[User, Depends(require(Permission.ALERTS_ASSIGN))]):
    """Monitoring officers who work in the facilities of the person asking."""
    return workload(db, user)


def workload(db: DbSession, user: User) -> list[OfficerWorkload]:
    alerts = dict(db.execute(
        select(Alert.assigned_to_id, func.count())
        .where(Alert.status != AlertStatus.RESOLVED, Alert.assigned_to_id.is_not(None),
               scope.alerts(user))
        .group_by(Alert.assigned_to_id)
    ).all())
    incidents = dict(db.execute(
        select(incident_officers.c.officer_id, func.count())
        .join(Incident, Incident.id == incident_officers.c.incident_id)
        .where(Incident.status != IncidentStatus.RESOLVED, scope.incidents(user))
        .group_by(incident_officers.c.officer_id)
    ).all())
    waiting = dict(db.execute(
        select(Alert.assigned_to_id, func.count())
        .where(Alert.status == AlertStatus.PENDING, Alert.assigned_to_id.is_not(None),
               scope.alerts(user))
        .group_by(Alert.assigned_to_id)
    ).all())
    officers = db.scalars(
        select(User).join(User.role)
        # Whoever still holds open alerts is listed as well, so no alert is lost with them.
        .where(or_(User.id.in_(alerts), and_(
            User.is_active, Role.name.in_(roles_with(Permission.ALERTS_RESPOND)))))
        .order_by(User.full_name)
    )
    mine = scope.facility_ids(user)
    return [
        OfficerWorkload(
            id=officer.id, full_name=officer.full_name, role_label=officer.role.label,
            open_alerts=alerts.get(officer.id, 0),
            pending_alerts=waiting.get(officer.id, 0),
            can_be_assigned=officer.is_active and can(officer, Permission.ALERTS_RESPOND),
            open_incidents=incidents.get(officer.id, 0),
        )
        for officer in officers
        if officer.id in alerts or mine is None or (theirs := scope.facility_ids(officer)) is None
        or theirs & mine
    ]
