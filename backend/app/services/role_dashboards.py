"""The figures of the four dashboards. Each role gets the ones its work depends on."""

from collections import Counter
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import utcnow
from app.models import (
    ActionType, Alert, AlertStatus, AnalystFinding, AuditLog, Facility, Incident, IncidentAction,
    IncidentStatus, LiveFeedSession, Priority, Recording, RecordingStatus, Role, SessionStatus,
    Telephone, User, UserSession,
)
from app.schemas import (
    AdminDashboard, AnalystDashboard, FacilityOverview, OfficerDashboard, RoleCount, SecurityEvents,
    SuperintendentDashboard, TelephoneCounts,
)
from app.services import retention, scope, security_policy, telephones

URGENT = (Priority.HIGH, Priority.CRITICAL)
OPEN = Alert.status != AlertStatus.RESOLVED


def _count(db: Session, model, *conditions) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0


def _today() -> datetime:
    zone = ZoneInfo(get_settings().timezone)
    return datetime.combine(datetime.now(zone).date(), time.min, zone).astimezone(timezone.utc)


def admin(db: Session, user: User) -> AdminDashboard:
    now = utcnow()
    week = now - timedelta(days=7)
    idle = timedelta(minutes=security_policy.current(db)["session_idle_minutes"])
    accounts = db.execute(select(Role.name, Role.label, User.is_active, func.count(User.id))
                          .outerjoin(User, User.role_id == Role.id)
                          .group_by(Role.id, Role.name, Role.label, User.is_active)
                          .order_by(Role.id)).all()
    roles: dict[str, RoleCount] = {}
    for name, label, active, number in accounts:
        row = roles.setdefault(name, RoleCount(role=name, label=label, active=0, inactive=0))
        if active:
            row.active = number
        elif active is not None:
            row.inactive = number

    def events(*names: str, failed: bool | None = None) -> int:
        wanted = [AuditLog.created_at >= week, or_(*(AuditLog.action.like(n) for n in names))]
        if failed is not None:
            wanted.append(AuditLog.success.is_(not failed))
        return _count(db, AuditLog, *wanted)

    policy = retention.current(db)
    return AdminDashboard(
        roles=list(roles.values()),
        locked_accounts=_count(db, User, User.is_active, User.locked_until > now),
        must_change_password=_count(db, User, User.is_active, User.must_change_password.is_(True)),
        signed_in=db.scalar(
            select(func.count(func.distinct(UserSession.user_id)))
            .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now,
                   UserSession.last_seen_at > now - idle)) or 0,
        facilities=_count(db, Facility),
        telephones=TelephoneCounts(**telephones.counts(db, user)),
        retention_enabled=policy["enabled"], retention_days=policy["days"],
        security=SecurityEvents(
            failed_sign_ins=events("auth.login%", failed=True),
            refused=events("%.refused"), account_changes=events("user.%", failed=False),
            password_changes=events("profile.password_changed", "%password_reset%",
                                    "user.password_set", failed=False),
            settings_changes=events("settings.%"),
        ),
    )


def superintendent(db: Session, user: User) -> SuperintendentDashboard:
    mine = scope.alerts(user)

    def by_facility(column, model, *conditions) -> dict[int | None, int]:
        return dict(db.execute(select(column, func.count()).select_from(model).where(*conditions)
                               .group_by(column)).all())

    def alerts(*conditions) -> dict[int | None, int]:
        return dict(db.execute(select(Recording.facility_id, func.count()).select_from(Alert)
                               .join(Alert.recording).where(mine, OPEN, *conditions)
                               .group_by(Recording.facility_id)).all())

    phones = by_facility(Telephone.facility_id, Telephone, Telephone.is_active)
    calls = by_facility(LiveFeedSession.facility_id, LiveFeedSession, scope.sessions(user),
                        LiveFeedSession.status == SessionStatus.ACTIVE)
    open_alerts, urgent = alerts(), alerts(Alert.priority.in_(URGENT))
    unassigned = alerts(Alert.assigned_to_id.is_(None))
    escalated = alerts(Alert.status == AlertStatus.ESCALATED)
    places = [(f.id, f.code, f.name) for f in
              db.scalars(select(Facility).where(scope.facilities(user)).order_by(Facility.name))]
    if None in open_alerts:
        places.append((None, None, "Facility not recorded"))
    oldest = db.scalar(select(func.min(Alert.created_at)).where(mine, OPEN))
    incidents = scope.incidents(user)
    return SuperintendentDashboard(
        facilities=[
            FacilityOverview(
                code=code, name=name, telephones=phones.get(key, 0), active_calls=calls.get(key, 0),
                open_alerts=open_alerts.get(key, 0), urgent_alerts=urgent.get(key, 0),
                unassigned_alerts=unassigned.get(key, 0), escalated_alerts=escalated.get(key, 0),
            )
            for key, code, name in places
        ],
        open_critical=_count(db, Alert, mine, OPEN, Alert.priority == Priority.CRITICAL),
        escalated=sum(escalated.values()), unassigned=sum(unassigned.values()),
        open_alerts=sum(open_alerts.values()), oldest_open_alert=oldest,
        open_incidents=_count(db, Incident, incidents, Incident.status != IncidentStatus.RESOLVED),
        awaiting_approval=_count(db, Incident, incidents,
                                 Incident.closure_requested_at.is_not(None)),
        open_findings=_count(db, AnalystFinding, scope.findings(user),
                             AnalystFinding.answered_at.is_(None)),
        active_calls=sum(calls.values()),
    )


def officer(db: Session, user: User) -> OfficerDashboard:
    mine, visible = Alert.assigned_to_id == user.id, scope.alerts(user)
    counts = Counter(dict(db.execute(select(Alert.status, func.count()).where(mine, visible)
                                     .group_by(Alert.status)).all()))
    today = _today()
    return OfficerDashboard(
        to_acknowledge=counts[AlertStatus.PENDING], in_review=counts[AlertStatus.ACKNOWLEDGED],
        escalated=counts[AlertStatus.ESCALATED],
        unassigned=_count(db, Alert, visible, Alert.assigned_to_id.is_(None),
                          Alert.status == AlertStatus.PENDING),
        open_incidents=_count(db, Incident, scope.incidents(user),
                              Incident.officers.any(User.id == user.id),
                              Incident.status != IncidentStatus.RESOLVED),
        awaiting_approval=_count(db, Incident, scope.incidents(user),
                                 Incident.closure_requested_at.is_not(None)),
        open_findings=_count(db, AnalystFinding, scope.findings(user),
                             AnalystFinding.answered_at.is_(None)),
        active_calls=_count(db, LiveFeedSession, scope.sessions(user),
                            LiveFeedSession.status == SessionStatus.ACTIVE),
        calls_today=_count(db, LiveFeedSession, LiveFeedSession.started_by_id == user.id,
                           LiveFeedSession.started_at >= today),
        reviewed_today=_count(db, IncidentAction, IncidentAction.actor_id == user.id,
                              IncidentAction.created_at >= today,
                              IncidentAction.action == ActionType.RESOLVED),
    )


def analyst(db: Session, user: User) -> AnalystDashboard:
    within = scope.recordings(user)
    done = Recording.status == RecordingStatus.COMPLETED
    first, last, seconds = db.execute(select(
        func.min(Recording.recorded_at), func.max(Recording.recorded_at),
        func.sum(Recording.duration_seconds)).where(within, done)).one()
    own = AnalystFinding.author_id == user.id
    return AnalystDashboard(
        conversations=_count(db, Recording, within, done),
        with_audio=_count(db, Recording, within, done, Recording.storage_name.is_not(None)),
        flagged=_count(db, Recording, within, done, Recording.alerts.any()),
        audio_hours=round((seconds or 0) / 3600, 1), first=first, last=last,
        findings=_count(db, AnalystFinding, own),
        findings_waiting=_count(db, AnalystFinding, own, AnalystFinding.answered_at.is_(None)),
    )
