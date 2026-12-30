"""Alert list, CSV export, alert detail and the steps officers take on an alert."""

import csv
import io
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.permissions import Permission
from app.db import hold, utcnow
from app.deps import AlertFilters, DbSession, Filters, can, require
from app.models import (
    ActionType, Alert, AlertStatus, ConversationAnalysis, Incident, IncidentAction, LiveFeedSession,
    OfficerFinding, OfficerRemark, Priority, Recording, SessionStatus, Telephone, User, Verdict,
)
from app.routers.recordings import line_out
from app.schemas import (
    Acknowledgement, AlertActionOut, AlertDetail, AlertPage, AlertRow, AssessmentOut, AssignRequest,
    EarlierCallsOut, EchoOut,
    FindingRequest, IncidentRef, Notice, NoticesOut, OfficerFindingOut, OfficerOut, Provenance,
    ReadRequest, ReasonRequest, RemarkOut, RemarkRequest, ResolveRequest,
)
from app.services import analysis, audit, concerns, earlier_calls, reads, reviews, scope, search
from app.services.analytics import PRIORITY_RANK, apply_alert_filters
from app.services.reviews import Refused

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

Viewer = Annotated[User, Depends(require(Permission.ALERTS_VIEW))]
Reviewer = Annotated[User, Depends(require(Permission.ALERTS_REVIEW))]

SORTS = {
    "newest": (Alert.created_at.desc(), Alert.id.desc()),
    "oldest": (Alert.created_at.asc(), Alert.id.asc()),
    "priority": (PRIORITY_RANK.desc(), Alert.created_at.desc(), Alert.id.desc()),
}
MAX_EXPORT_ROWS = 5000

SearchTerm = Annotated[str, Query(max_length=120)]
Assigned = Annotated[Literal["me", "nobody"] | None, Query()]
InIncident = Annotated[bool | None, Query(description="Only alerts in, or not in, an incident")]


def _matching_alerts(
    db: Session, filters: AlertFilters, status: AlertStatus | None, q: str, assigned: str | None,
    user: User, active_call: bool = False,
) -> Select:
    """The table and the CSV export share this, so they always contain the same alerts."""
    statement = apply_alert_filters(select(Alert).join(Alert.recording), filters)
    if status:
        statement = statement.where(Alert.status == status)
    if assigned:
        holder = user.id if assigned == "me" else None
        statement = statement.where(Alert.assigned_to_id == holder)
    if active_call:
        statement = statement.where(
            Recording.live_session.has(LiveFeedSession.status == SessionStatus.ACTIVE)
        )
    if term := q.strip():
        def contains(column):
            return column.icontains(term, autoescape=True)

        matches = [
            *map(contains, (Alert.code, Recording.code, Recording.title, Recording.location)),
            Recording.telephone.has(or_(*map(contains, (Telephone.code, Telephone.name)))),
            Recording.live_session.has(contains(LiveFeedSession.code)),
        ]
        if can(user, Permission.TRANSCRIPTS_VIEW):
            # Searching withheld text would let a restricted role infer what it says.
            matches.append(Alert.id.in_(search.alerts_quoting(db, term)))
        statement = statement.where(or_(*matches))
    return statement


ROW_OPTIONS = (
    joinedload(Alert.assigned_to), joinedload(Alert.incident),
    selectinload(Alert.recording).options(
        joinedload(Recording.telephone), joinedload(Recording.live_session)
    ),
)


def review_status(alert: Alert) -> str | None:
    """Only an officer's finding moves an alert on from "requires review". Closing it does not."""
    if alert.verdict == Verdict.CONFIRMED:
        return "officer_verified"
    if alert.verdict == Verdict.NOT_CONFIRMED:
        return "not_substantiated"
    if alert.verdict is None and alert.status == AlertStatus.RESOLVED:
        return None
    return "requires_review"


def row_fields(alert: Alert, show_text: bool) -> dict:
    return {
        "code": alert.code,
        "recording_code": alert.recording.code,
        "recording_title": alert.recording.title,
        "location": alert.recording.location,
        "telephone": alert.recording.telephone,
        "session_code": alert.recording.live_session.code if alert.recording.live_session else None,
        "call_active": bool(
            alert.recording.live_session
            and alert.recording.live_session.status == SessionStatus.ACTIVE
        ),
        "language": alert.recording.language,
        "category": alert.category,
        "priority": alert.priority,
        "status": alert.status,
        "evidence": alert.evidence if show_text else None,
        "evidence_translation": alert.evidence_translation if show_text else None,
        "evidence_restricted": not show_text,
        "start_seconds": alert.start_seconds,
        "end_seconds": alert.end_seconds,
        "speakers": alert.speakers or [],
        "assigned_to": alert.assigned_to.full_name if alert.assigned_to else None,
        "verdict": alert.verdict,
        "review_status": review_status(alert),
        "incident_code": alert.incident.code if alert.incident else None,
        "created_at": alert.created_at,
        "is_demo": alert.is_demo,
    }


@router.get("", response_model=AlertPage)
def list_alerts(
    db: DbSession,
    user: Viewer,
    filters: Filters,
    status: AlertStatus | None = None,
    q: SearchTerm = "",
    assigned: Assigned = None,
    in_incident: InIncident = None,
    active_call: Annotated[bool, Query(description="Only from calls in progress")] = False,
    sort: Literal["newest", "oldest", "priority"] = "newest",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
):
    show_text = can(user, Permission.TRANSCRIPTS_VIEW)
    everything = _matching_alerts(db, filters, None, q, assigned, user, active_call)
    if in_incident is not None:
        linked = Alert.incident_id.is_not(None)
        everything = everything.where(linked if in_incident else ~linked)
    counts = dict(db.execute(
        everything.with_only_columns(Alert.status, func.count(), maintain_column_froms=True)
        .group_by(Alert.status)
    ).all())
    statement = everything.where(Alert.status == status) if status else everything
    alerts = db.scalars(
        statement
        .options(*ROW_OPTIONS)
        .order_by(*SORTS[sort])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    unread = reads.unread_among(db, user, alerts) if can(user, Permission.ALERTS_REVIEW) else set()
    return AlertPage(
        items=[
            AlertRow(**row_fields(alert, show_text), unread=alert.id in unread) for alert in alerts
        ],
        total=counts.get(status, 0) if status else sum(counts.values()),
        status_counts={item: counts.get(item, 0) for item in AlertStatus},
        page=page, page_size=page_size,
    )


def _notices(db: Session, user: User) -> NoticesOut:
    waiting = select(Alert).where(scope.alerts(user), Alert.status == AlertStatus.PENDING)
    urgent = db.scalars(
        waiting.where(
            Alert.priority.in_([Priority.HIGH, Priority.CRITICAL]),
            Alert.created_at > utcnow() - timedelta(days=1),
        )
        .options(*ROW_OPTIONS).order_by(Alert.id.desc()).limit(50)
    )
    rows = [row_fields(alert, show_text=False) for alert in urgent]
    unread, newest = db.execute(
        waiting.where(~reads.has_read(user))
        .with_only_columns(func.count(Alert.id), func.max(Alert.created_at))
    ).one()
    return NoticesOut(
        unread=unread, newest=newest,
        urgent=[Notice(**{key: row[key] for key in Notice.model_fields}) for row in rows],
    )


@router.get("/notifications", response_model=NoticesOut)
def new_alerts(db: DbSession, user: Reviewer):
    """For the pop-ups and the counter. Only people who act on alerts, only alerts they may see."""
    return _notices(db, user)


@router.post("/read", response_model=NoticesOut)
def mark_read(body: ReadRequest, db: DbSession, user: Reviewer):
    """The person asking has seen these alerts. Nothing about the alerts changes, for anybody."""
    seen = select(Alert.id).where(scope.alerts(user))
    if body.raised_until:
        seen = seen.where(
            Alert.status == AlertStatus.PENDING, Alert.created_at <= body.raised_until)
    else:
        seen = seen.where(Alert.code.in_(body.codes))
    reads.mark(db, user, seen)
    db.commit()
    return _notices(db, user)


def _place(recording: Recording) -> tuple[str, str, str, str]:
    phone, session = recording.telephone, recording.live_session
    return (
        *((phone.code, phone.prison, phone.block) if phone else ("", "", "")),
        session.code if session else "",
    )


def _csv_safe(value) -> str:
    """Stop spreadsheets from running a cell that starts like a formula."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.get("/export.csv")
def export_alerts(
    request: Request,
    db: DbSession,
    user: Annotated[User, Depends(require(Permission.ALERTS_VIEW, Permission.REPORTS_VIEW))],
    filters: Filters,
    status: AlertStatus | None = None,
    q: SearchTerm = "",
    assigned: Assigned = None,
    active_call: bool = False,
):
    """Conversation text is left out on purpose: exported files leave the access controls."""
    alerts = db.scalars(
        _matching_alerts(db, filters, status, q, assigned, user, active_call)
        .options(*ROW_OPTIONS)
        .order_by(*SORTS["newest"])
        .limit(MAX_EXPORT_ROWS)
    ).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Alert ID", "Telephone ID", "Prison", "Block", "Session ID", "Recording ID", "Category", "Priority", "Status", "Location", "Language",
        "Assigned to", "Officer finding", "Incident ID", "Created (UTC)", "Resolved (UTC)", "Data type",
    ])
    for alert in alerts:
        writer.writerow([_csv_safe(value) for value in (
            alert.code, *_place(alert.recording), alert.recording.code, alert.category.value, alert.priority.value,
            alert.status.value, alert.recording.location, alert.recording.language,
            alert.assigned_to.full_name if alert.assigned_to else "",
            alert.verdict.value if alert.verdict else "",
            alert.incident.code if alert.incident else "",
            alert.created_at.strftime("%Y-%m-%d %H:%M"),
            alert.resolved_at.strftime("%Y-%m-%d %H:%M") if alert.resolved_at else "",
            "DEMO DATA" if alert.is_demo else "Operational",
        )])

    audit.record(db, request, "alerts.exported", user_id=user.id, entity_type="alert",
                 detail={"rows": len(alerts), "start": str(filters.start), "end": str(filters.end)})
    db.commit()
    filename = f"alerts_{filters.start}_{filters.end}.csv"
    return Response(
        "\ufeff" + buffer.getvalue(),  # the BOM makes Excel read it as UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{code}", response_model=AlertDetail)
def get_alert(code: str, request: Request, db: DbSession, user: Viewer):
    detail = _detail(db, request, code, user)
    if can(user, Permission.TRANSCRIPTS_VIEW):
        audit.record(db, request, "alert.viewed", user_id=user.id,
                     entity_type="alert", entity_id=code)
        db.commit()
    return detail


@router.get("/{code}/earlier-calls", response_model=EarlierCallsOut)
def get_earlier_calls(
    code: str, request: Request, db: DbSession,
    user: Annotated[User, Depends(require(Permission.ALERTS_VIEW, Permission.TRANSCRIPTS_VIEW))],
):
    """The same expressions in earlier calls of this telephone. It links calls, never people."""
    alert = scope.find(db, request, user, Alert, code, *ROW_OPTIONS)
    echoes, compared = earlier_calls.find(db, user, alert)
    audit.record(db, request, "alert.earlier_calls_viewed", user_id=user.id, entity_type="alert",
                 entity_id=code, detail={"recordings": [e.recording.code for e in echoes]})
    db.commit()
    return EarlierCallsOut(
        telephone=alert.recording.telephone, calls_compared=compared,
        echoes=[
            EchoOut(
                recording_code=e.recording.code, recorded_at=e.recording.recorded_at, words=e.words,
                lines=[line_out(s) for s in e.recording.segments if s.position in e.lines],
                alert_codes=[a.code for a in e.recording.alerts],
            )
            for e in echoes
        ],
    )


def _assessments(db: Session, alert: Alert, show_text: bool) -> list[AssessmentOut]:
    ids = {item.analysis_id for item in alert.assessments}
    runs = {run.id: run for run in db.scalars(
        select(ConversationAnalysis).where(ConversationAnalysis.id.in_(ids)))} if show_text else {}
    return [
        AssessmentOut(
            outcome=a.outcome, category=a.category, priority=a.priority, lines=a.lines,
            signs=a.signs, explanation=concerns.explanation(a, alert, runs), engine=a.engine,
            prompt_version=a.prompt_version, heard_seconds=a.heard_seconds, created_at=a.created_at,
        )
        for a in alert.assessments
    ]


def _detail(db: Session, request: Request, code: str, user: User) -> AlertDetail:
    alert = scope.find(
        db, request, user, Alert, code, *ROW_OPTIONS,
        selectinload(Alert.assessments), selectinload(Alert.actions).joinedload(IncidentAction.actor),
        selectinload(Alert.remarks).joinedload(OfficerRemark.author),
        selectinload(Alert.findings).joinedload(OfficerFinding.officer),
    )

    # Notes can describe what was said, so they follow the same rule as the transcript.
    show_text = can(user, Permission.TRANSCRIPTS_VIEW)
    officer = alert.assigned_to
    acknowledged = next(
        (a for a in reversed(alert.actions) if a.action == ActionType.ACKNOWLEDGED), None
    )
    incident = alert.incident and db.scalar(
        select(Incident).where(Incident.id == alert.incident_id, scope.incidents(user)))
    return AlertDetail(
        **row_fields(alert, show_text),
        signs=alert.signs or [], assessments=_assessments(db, alert, show_text),
        reasoning=alert.reasoning if show_text else None,
        uncertainties=alert.uncertainties if show_text else [],
        recommended_review=alert.recommended_review if show_text else None,
        analysis_engine=alert.analysis_engine,
        provenance=Provenance(
            engine=alert.analysis_engine,
            is_ai=alert.analysis_engine not in {*analysis.NOT_AI, "demo-seed"},
            prompt_version=alert.prompt_version, analyzed_at=alert.analyzed_at,
            model_confidence=alert.model_confidence,
            transcription_clarity=alert.transcription_clarity,
            context_completeness=alert.context_completeness,
            evidence_line_count=len(alert.evidence_lines or []),
            context_lines=alert.context_lines or [],
            session_code=alert.recording.live_session.code
            if alert.recording.live_session else None,
        ),
        requires_human_review=alert.requires_human_review,
        actions=[
            AlertActionOut(
                id=item.id,
                action=item.action,
                actor=item.actor.full_name if item.actor else None,
                from_status=item.from_status,
                to_status=item.to_status,
                note=item.note if show_text else None,
                created_at=item.created_at,
            )
            for item in alert.actions
        ],
        assigned_officer=OfficerOut(
            id=officer.id, full_name=officer.full_name, role_label=officer.role.label
        ) if officer else None,
        acknowledged=Acknowledgement(
            by=acknowledged.actor.full_name, at=acknowledged.created_at
        ) if acknowledged and alert.status != AlertStatus.PENDING else None,
        officer_findings=[
            OfficerFindingOut(
                id=item.id, officer=item.officer.full_name, officer_role=item.officer.role.label,
                verdict=item.verdict, note=item.note, created_at=item.created_at,
                is_current=alert.verdict is not None and item is alert.findings[-1],
            )
            for item in alert.findings
        ] if show_text else [],
        remarks=[
            RemarkOut(
                id=item.id, author=item.author.full_name, author_role=item.author.role.label,
                body=item.body, created_at=item.created_at,
            )
            for item in alert.remarks
        ] if show_text else [],
        incident=IncidentRef(
            code=incident.code, title=incident.title, status=incident.status
        ) if incident and show_text else None,
        allowed_steps=reviews.allowed_steps(alert, user),
    )


# --- Officer steps -------------------------------------------------------------

@contextmanager
def officer_step(
    db: Session, request: Request, user: User, record: str, code: str
) -> Iterator[None]:
    """Save the step, or undo all of it. An attempt that was not permitted is also recorded."""
    user_id = user.id
    try:
        yield
    except Refused as refusal:
        db.rollback()
        if refusal.status == 403:
            audit.record(db, request, f"{record}.refused", user_id=user_id, entity_type=record,
                         entity_id=code, detail={"reason": refusal.message}, success=False)
            db.commit()
        raise HTTPException(refusal.status, refusal.message) from None
    db.commit()


def alerts_for_change(
    db: Session, request: Request, user: User, codes: list[str]
) -> list[Alert]:
    """Hold the alerts first, then read them, so a decision is never based on an old state."""
    wanted = set(codes)
    hold(db, Alert, wanted)
    alerts = db.scalars(
        select(Alert).where(Alert.code.in_(wanted), scope.alerts(user)).order_by(Alert.id)
    ).all()
    if missing := wanted - {alert.code for alert in alerts}:
        raise scope.not_found(db, request, user, Alert, missing)
    return list(alerts)


def reviewing_officer(db: Session, user_id: int) -> User:
    """A person who can be given work: an active monitoring officer."""
    officer = db.get(User, user_id)
    if officer is None or not officer.is_active or not can(officer, Permission.ALERTS_RESPOND):
        raise HTTPException(422, "Choose an active monitoring officer.")
    return officer


@router.post("/{code}/acknowledge", response_model=AlertDetail)
def acknowledge(code: str, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.acknowledge(db, request, alert, user)
    return _detail(db, request, code, user)


@router.post("/{code}/assign", response_model=AlertDetail)
def assign(code: str, body: AssignRequest, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    officer = reviewing_officer(db, body.officer_id)
    with officer_step(db, request, user, "alert", code):
        reviews.assign(db, request, alert, user, officer)
    return _detail(db, request, code, user)


@router.post("/{code}/remarks", response_model=AlertDetail)
def add_remark(code: str, body: RemarkRequest, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.add_remark(db, request, alert, user, body.body)
    return _detail(db, request, code, user)


@router.post("/{code}/finding", response_model=AlertDetail)
def record_finding(
    code: str, body: FindingRequest, request: Request, db: DbSession, user: Reviewer
):
    """The officer's own conclusion after reviewing the evidence."""
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.record_finding(db, request, alert, user, body.verdict, body.note)
    return _detail(db, request, code, user)


@router.post("/{code}/escalate", response_model=AlertDetail)
def escalate(code: str, body: ReasonRequest, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.escalate(db, request, alert, user, body.reason)
    return _detail(db, request, code, user)


@router.post("/{code}/resolve", response_model=AlertDetail)
def resolve(code: str, body: ResolveRequest, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.resolve(db, request, alert, user, body.note)
    return _detail(db, request, code, user)


@router.post("/{code}/reopen", response_model=AlertDetail)
def reopen(code: str, body: ReasonRequest, request: Request, db: DbSession, user: Reviewer):
    [alert] = alerts_for_change(db, request, user, [code])
    with officer_step(db, request, user, "alert", code):
        reviews.reopen(db, request, alert, user, body.reason)
    return _detail(db, request, code, user)
