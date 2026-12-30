"""Figures for the Reports page. All of them are counted from stored rows."""

from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.deps import AlertFilters
from app.models import (
    ActionType, Alert, AlertStatus, Category, Incident, IncidentAction, IncidentEvent,
    IncidentEventType, LiveFeedSession, Priority, Recording, RecordingSource, RecordingStatus, User,
)
from app.schemas import (
    CategoryReport, IncidentReport, MonitoringReport, OfficerReport, PendingReport, PlaceReport,
    Report,
)
from app.services import scope
from app.services.analytics import apply_alert_filters, in_place

UNKNOWN = "Not recorded"
MAX_ROWS = 200


def _places(recordings, alerts, key) -> list[PlaceReport]:
    calls, found = defaultdict(list), defaultdict(list)
    for recording in recordings:
        calls[key(recording.telephone)].append(recording)
    for alert in alerts:
        found[key(alert.recording.telephone)].append(alert)
    rows = []
    for place in calls.keys() | found.keys():
        mine, raised = calls[place], found[place]
        code, name, prison, block = place
        rows.append(PlaceReport(
            telephone_code=code, name=name, prison=prison, block=block,
            conversations=len(mine),
            live_calls=sum(r.source != RecordingSource.UPLOAD for r in mine),
            minutes=round(sum(r.duration_seconds for r in mine) / 60, 1),
            failed=sum(r.status == RecordingStatus.FAILED for r in mine),
            flagged=len({a.recording_id for a in raised}), alerts=len(raised),
            urgent=sum(a.priority in (Priority.HIGH, Priority.CRITICAL) for a in raised),
            pending=sum(a.status == AlertStatus.PENDING for a in raised),
        ))
    # Known places in order, the conversations without a telephone last.
    return sorted(rows, key=lambda r: (r.prison == UNKNOWN, r.prison, r.block, r.telephone_code or ""))


def _telephone(phone):
    return (phone.code, phone.name, phone.prison, phone.block) if phone else (
        None, UNKNOWN, UNKNOWN, UNKNOWN)


def _block(phone):
    return (None, phone.block, phone.prison, phone.block) if phone else (
        None, UNKNOWN, UNKNOWN, UNKNOWN)


def build(
    db: Session, filters: AlertFilters, show_text: bool, show_officers: bool = True
) -> Report:
    lower, upper = filters.bounds
    recordings = db.scalars(in_place(
        select(Recording).where(Recording.recorded_at >= lower, Recording.recorded_at < upper),
        filters, Recording.telephone,
    ).options(joinedload(Recording.telephone))).all()
    alerts = db.scalars(apply_alert_filters(select(Alert), filters).options(
        joinedload(Alert.recording).joinedload(Recording.telephone), joinedload(Alert.assigned_to)
    ).order_by(Alert.created_at)).all()

    by_category = defaultdict(list)
    for alert in alerts:
        by_category[alert.category].append(alert)

    incidents = db.scalars(
        select(Incident).where(Incident.created_at >= lower, Incident.created_at < upper,
                               scope.incidents(filters.viewer)).options(
            selectinload(Incident.alerts).joinedload(Alert.recording).joinedload(Recording.telephone),
            selectinload(Incident.officers), selectinload(Incident.events),
        ).order_by(Incident.created_at.desc())
    ).all()
    if filters.telephone or filters.prison or filters.block or filters.facility:
        shown = {alert.id for alert in alerts}
        incidents = [i for i in incidents if any(a.id in shown for a in i.alerts)]

    sessions = db.scalars(in_place(
        select(LiveFeedSession).where(
            LiveFeedSession.started_at >= lower, LiveFeedSession.started_at < upper),
        filters, LiveFeedSession.telephone,
    ).options(
        joinedload(LiveFeedSession.telephone), joinedload(LiveFeedSession.started_by),
        joinedload(LiveFeedSession.recording).selectinload(Recording.alerts),
    ).order_by(LiveFeedSession.started_at.desc()).limit(MAX_ROWS)).all()

    return Report(
        start=filters.start, end=filters.end,
        telephones=_places(recordings, alerts, _telephone),
        blocks=_places(recordings, alerts, _block),
        categories=[
            CategoryReport(
                category=category, total=len(rows),
                by_priority={p: sum(a.priority == p for a in rows) for p in Priority},
                by_status={s: sum(a.status == s for a in rows) for s in AlertStatus},
                confirmed=sum(a.verdict == "confirmed" for a in rows),
                not_confirmed=sum(a.verdict == "not_confirmed" for a in rows),
            )
            for category in Category for rows in [by_category[category]]
        ],
        pending=[
            PendingReport(
                alert_code=a.code, category=a.category, priority=a.priority,
                telephone_code=a.recording.telephone.code if a.recording.telephone else None,
                block=a.recording.telephone.block if a.recording.telephone else None,
                assigned_to=a.assigned_to.full_name if a.assigned_to else None,
                created_at=a.created_at,
            )
            for a in alerts if a.status == AlertStatus.PENDING
        ][:MAX_ROWS],
        incidents=[
            IncidentReport(
                code=i.code, title=i.title if show_text else None, status=i.status,
                alert_codes=[a.code for a in i.alerts],
                telephone_codes=sorted({
                    a.recording.telephone.code for a in i.alerts if a.recording.telephone}),
                officers=[o.full_name for o in i.officers], events=len(i.events),
                created_at=i.created_at, resolved_at=i.resolved_at, is_demo=i.is_demo,
            )
            for i in incidents[:MAX_ROWS]
        ],
        officers=_officers(db, filters.viewer, lower, upper) if show_officers else None,
        monitoring=[
            MonitoringReport(
                session_code=s.code,
                telephone_code=s.telephone.code if s.telephone else None,
                block=s.telephone.block if s.telephone else None,
                started_by=s.started_by.full_name if s.started_by else None,
                started_at=s.started_at, ended_at=s.ended_at, status=s.status,
                end_reason=s.end_reason, heard_seconds=s.heard_seconds,
                alerts=len(s.recording.alerts) if s.recording else 0, is_demo=s.is_demo,
            )
            for s in sessions
        ],
    )


def _officers(db: Session, viewer: User, lower, upper) -> list[OfficerReport]:
    """Everything officers did in the period. The telephone filters do not apply here."""
    done: dict[int, Counter] = defaultdict(Counter)
    for actor, action, count in db.execute(
        select(IncidentAction.actor_id, IncidentAction.action, func.count())
        .where(IncidentAction.actor_id.is_not(None), IncidentAction.created_at >= lower,
               IncidentAction.created_at < upper,
               IncidentAction.alert.has(scope.alerts(viewer)))
        .group_by(IncidentAction.actor_id, IncidentAction.action)
    ):
        done[actor][action] += count
    cases: dict[int, Counter] = defaultdict(Counter)
    for actor, event, count in db.execute(
        select(IncidentEvent.actor_id, IncidentEvent.event, func.count())
        .where(IncidentEvent.created_at >= lower, IncidentEvent.created_at < upper,
               IncidentEvent.incident.has(scope.incidents(viewer)))
        .group_by(IncidentEvent.actor_id, IncidentEvent.event)
    ):
        cases[actor][event] += count
    calls = dict(db.execute(
        select(LiveFeedSession.started_by_id, func.count())
        .where(LiveFeedSession.started_at >= lower, LiveFeedSession.started_at < upper,
               LiveFeedSession.started_by_id.is_not(None), scope.sessions(viewer))
        .group_by(LiveFeedSession.started_by_id)
    ).all())
    people = db.scalars(
        select(User).where(User.id.in_(done.keys() | cases.keys() | calls.keys()))
        .order_by(User.full_name)
    )
    return [
        OfficerReport(
            officer=person.full_name, role=person.role.label,
            acknowledged=done[person.id][ActionType.ACKNOWLEDGED],
            assigned=done[person.id][ActionType.ASSIGNED],
            findings=done[person.id][ActionType.REVIEWED],
            remarks=done[person.id][ActionType.REMARK_ADDED]
            + cases[person.id][IncidentEventType.REMARK_ADDED],
            escalated=done[person.id][ActionType.ESCALATED],
            resolved=done[person.id][ActionType.RESOLVED],
            reopened=done[person.id][ActionType.REOPENED],
            incidents_opened=cases[person.id][IncidentEventType.CREATED],
            sessions_started=calls.get(person.id, 0),
        )
        for person in people
    ]
