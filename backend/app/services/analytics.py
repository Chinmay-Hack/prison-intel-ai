"""Dashboard figures. Everything here is computed from stored rows; nothing is hard-coded."""

from collections import Counter
from datetime import timedelta
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.deps import AlertFilters
from app.models import (
    Alert, AlertStatus, Category, Facility, Incident, IncidentStatus, LiveFeedSession, Priority, Recording,
    RecordingStatus, SessionStatus, Telephone,
)
from app.schemas import (
    CategoryCount, CountWithOpen, CountWithPrevious, DashboardOverview, DashboardRange,
    HighPriority, Kpis, LanguageCount, PendingReviews, ProcessingStats, ResolvedAlerts,
    TelephoneCounts, TrendPoint,
)
from app.services import scope, telephones

HIGH_PRIORITIES = (Priority.HIGH, Priority.CRITICAL)
WEEKLY_BUCKET_AFTER_DAYS = 31
PRIORITY_RANK = case(
    {priority.value: rank for rank, priority in enumerate(Priority)}, value=Alert.priority
)


def in_place(statement: Select, filters: AlertFilters, telephone) -> Select:
    """Keep what happened at the chosen station, prison or block. `telephone` is a relationship."""
    chosen = [
        column == value for column, value in (
            (Telephone.code, filters.telephone), (Telephone.prison, filters.prison),
            (Telephone.block, filters.block),
        ) if value
    ]
    if chosen:
        statement = statement.where(telephone.has(and_(*chosen)))
    # `telephone` belongs to recordings or to live sessions. Both note their facility.
    record = telephone.class_
    if filters.facility:
        statement = statement.where(record.facility_id.in_(
            select(Facility.id).where(Facility.code == filters.facility)))
    return statement.where(scope.of(record, filters.viewer)) if filters.viewer else statement


def apply_alert_filters(statement: Select, filters: AlertFilters) -> Select:
    lower, upper = filters.bounds
    statement = statement.where(Alert.created_at >= lower, Alert.created_at < upper)
    if filters.category:
        statement = statement.where(Alert.category == filters.category)
    if filters.priority:
        statement = statement.where(Alert.priority == filters.priority)
    return statement.where(Alert.recording_id.in_(
        in_place(select(Recording.id), filters, Recording.telephone)
    ))


def _alert_rows(db: Session, filters: AlertFilters):
    columns = select(
        Alert.category, Alert.priority, Alert.status, Alert.created_at, Alert.resolved_at,
        Alert.is_demo, Alert.recording_id,
    )
    return db.execute(apply_alert_filters(columns, filters)).all()


def _recording_rows(db: Session, filters: AlertFilters):
    lower, upper = filters.bounds
    return db.execute(in_place(
        select(
            Recording.status, Recording.language, Recording.duration_seconds,
            Recording.processing_seconds, Recording.is_demo,
        ).where(Recording.recorded_at >= lower, Recording.recorded_at < upper),
        filters, Recording.telephone,
    )).all()


def _trend(rows, filters: AlertFilters) -> tuple[str, list[TrendPoint]]:
    zone = ZoneInfo(get_settings().timezone)
    step = 7 if filters.days > WEEKLY_BUCKET_AFTER_DAYS else 1

    # Weeks are counted back from the end date so the most recent bucket is always complete.
    edges = []
    bucket_end = filters.end
    while bucket_end >= filters.start:
        edges.append((max(bucket_end - timedelta(days=step - 1), filters.start), bucket_end))
        bucket_end -= timedelta(days=step)
    edges.reverse()

    counts = [Counter() for _ in edges]
    for row in rows:
        age = (filters.end - row.created_at.astimezone(zone).date()).days
        counts[len(edges) - 1 - age // step][row.priority] += 1

    points = [
        TrendPoint(
            start=first, end=last, total=sum(count.values()),
            **{priority.value: count[priority] for priority in Priority},
        )
        for (first, last), count in zip(edges, counts)
    ]
    return ("week" if step == 7 else "day"), points


def _processing(rows) -> ProcessingStats:
    by_status = Counter(row.status for row in rows)
    done = [row for row in rows if row.status == RecordingStatus.COMPLETED]
    timed = [row for row in done if row.processing_seconds]
    compute = sum(row.processing_seconds for row in timed)
    languages = Counter(row.language for row in done if row.language)
    return ProcessingStats(
        completed=by_status[RecordingStatus.COMPLETED],
        processing=by_status[RecordingStatus.PROCESSING],
        queued=by_status[RecordingStatus.QUEUED],
        failed=by_status[RecordingStatus.FAILED],
        audio_hours=round(sum(row.duration_seconds for row in done) / 3600, 1),
        median_processing_seconds=(
            round(median(row.processing_seconds for row in timed), 1) if timed else None
        ),
        speed_factor=(
            round(sum(row.duration_seconds for row in timed) / compute, 1) if compute else None
        ),
        languages=[
            LanguageCount(language=code, count=count) for code, count in languages.most_common()
        ],
    )


def _history_covers(db: Session, filters: AlertFilters) -> bool:
    """Whether records already existed when this period began."""
    first = db.scalar(select(func.min(Recording.recorded_at)).where(
        scope.recordings(filters.viewer)))
    return first is not None and first < filters.bounds[0] + timedelta(days=1)


def _resolved(rows) -> list:
    return [row for row in rows if row.status == AlertStatus.RESOLVED]


def _hours_to_resolve(rows) -> float | None:
    hours = [
        (row.resolved_at - row.created_at).total_seconds() / 3600
        for row in _resolved(rows) if row.resolved_at
    ]
    return round(median(hours), 1) if hours else None


def _count(rows, matches) -> CountWithOpen:
    chosen = [row for row in rows if matches(row)]
    return CountWithOpen(value=len(chosen), open=len(chosen) - len(_resolved(chosen)))


def build_overview(db: Session, filters: AlertFilters) -> DashboardOverview:
    previous = filters.previous
    alerts, earlier_alerts = _alert_rows(db, filters), _alert_rows(db, previous)
    recordings, earlier_recordings = _recording_rows(db, filters), _recording_rows(db, previous)

    comparable = _history_covers(db, previous)

    def earlier(count: int) -> int | None:
        return count if comparable else None

    def is_high(row) -> bool:
        return row.priority in HIGH_PRIORITIES

    def is_completed(row) -> bool:
        return row.status == RecordingStatus.COMPLETED

    by_status = Counter(row.status for row in alerts)
    pending = Counter(row.priority for row in alerts if row.status == AlertStatus.PENDING)
    open_incidents = db.scalar(
        select(func.count()).select_from(Incident)
        .where(Incident.status != IncidentStatus.RESOLVED, scope.incidents(filters.viewer))
    )
    active_sessions = db.scalar(in_place(
        select(func.count()).select_from(LiveFeedSession)
        .where(LiveFeedSession.status == SessionStatus.ACTIVE),
        filters, LiveFeedSession.telephone,
    ))
    totals = Counter(row.category for row in alerts)
    still_open = Counter(row.category for row in alerts if row.status != AlertStatus.RESOLVED)
    bucket, trend = _trend(alerts, filters)

    return DashboardOverview(
        range=DashboardRange(
            start=filters.start, end=filters.end,
            previous_start=previous.start, previous_end=previous.end,
        ),
        kpis=Kpis(
            recordings_analyzed=CountWithPrevious(
                value=sum(map(is_completed, recordings)),
                previous=earlier(sum(map(is_completed, earlier_recordings))),
            ),
            active_sessions=active_sessions or 0,
            flagged_conversations=len({row.recording_id for row in alerts}),
            total_alerts=CountWithPrevious(
                value=len(alerts), previous=earlier(len(earlier_alerts))
            ),
            pending_reviews=PendingReviews(
                value=sum(pending.values()),
                by_priority={priority: pending[priority] for priority in Priority},
            ),
            acknowledged=by_status[AlertStatus.ACKNOWLEDGED],
            escalated=by_status[AlertStatus.ESCALATED],
            critical=_count(alerts, lambda row: row.priority == Priority.CRITICAL),
            emergency=_count(alerts, lambda row: row.category == Category.EMERGENCY_DISTRESS),
            open_incidents=open_incidents or 0,
            high_priority=HighPriority(
                value=sum(map(is_high, alerts)),
                previous=earlier(sum(map(is_high, earlier_alerts))),
                open=sum(is_high(r) and r.status != AlertStatus.RESOLVED for r in alerts),
            ),
            resolved=ResolvedAlerts(
                value=len(_resolved(alerts)),
                previous=earlier(len(_resolved(earlier_alerts))),
                median_hours_to_resolve=_hours_to_resolve(alerts),
            ),
        ),
        categories=sorted(
            (
                CategoryCount(category=c, total=totals[c], open=still_open[c])
                for c in Category
            ),
            key=lambda item: -item.total,
        ),
        telephones=TelephoneCounts(**telephones.counts(db, filters.viewer)),
        trend_bucket=bucket,
        trend=trend,
        processing=_processing(recordings),
        contains_demo_data=any(row.is_demo for row in (*alerts, *recordings)),
    )
