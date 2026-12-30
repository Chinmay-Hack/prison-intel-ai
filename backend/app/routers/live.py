"""Live monitoring: start calls between two phones or play prerecorded audio, and follow them."""

import asyncio
import time
import wave
from typing import Annotated

from fastapi import (
    APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, object_session, selectinload

from app.core import qr
from app.core.config import get_settings
from app.core.permissions import Permission
from app.db import SessionLocal
from app.deps import DbSession, allow, find_session, require
from app.models import (
    Alert, CallParticipant, LiveFeedSession, Recording, RecordingSource, SessionStatus, Side,
    SpeakerChannel, Telephone, User,
)
from app.routers.alerts import officer_step
from app.routers.recordings import channels_out, line_out
from app.scenarios import SCENARIOS
from app.schemas import (
    CallLoad, DraftOut, JoiningOut, JoiningPlace, LiveAlert, LiveDetail, LiveList, LiveRecording,
    LiveRequest, LiveRow, LiveSources, LiveState, LiveUpdate, LiveWork, LoadOut, PhoneCallRequest,
    PhoneOut, Reading, ScenarioOut,
)
from app.services import (
    audit, gpu, languages, live, load, phone_door, pipeline, scope, telephones,
    two_phone,
)

router = APIRouter(prefix="/api/live", tags=["live"])

NEEDED = (Permission.LIVE_VIEW, Permission.TRANSCRIPTS_VIEW)
# Watching. Steps on a call in progress also need `live.can_control`.
Monitoring = Annotated[User, Depends(require(*NEEDED))]
# Starting calls is the monitoring officers' work.
Starter = Annotated[User, Depends(require(Permission.MONITORING_MANAGE, *NEEDED))]
RECENT = 8
MAX_LISTED = 50
PUSH_SECONDS = 0.2
REFRESH_SECONDS = 2.0  # how long shown delays may be out of date


def _state(session: LiveFeedSession, monitor: live.Monitor | None) -> LiveState:
    if session.status == SessionStatus.ENDED:
        return "ended"
    if session.status == SessionStatus.ACTIVE and session.code in live.waiting:
        return "waiting"
    if session.status == SessionStatus.FAILED or monitor is None:
        return "failed"
    if monitor.closing:
        return "finishing"
    if monitor.feed_lost_at is not None:
        return "disconnected"
    return "paused" if session.paused_at else "running"


def _work(monitor: live.Monitor | None) -> LiveWork | None:
    if monitor is None:
        return None
    return LiveWork(
        transcribing=monitor.transcribing, analyzing=monitor.analyzing,
        speech_queue=gpu.speech.position(monitor.code),
        analysis_queue=gpu.language.position(monitor.code),
        behind_seconds=monitor.behind_seconds, unread_lines=monitor.unread_lines,
        is_urgent=monitor.urgent, speech_delay=monitor.speech_delay,
        analysis_seconds=monitor.analysis_seconds,
    )


def _phones(session: LiveFeedSession, db: Session) -> list[PhoneOut]:
    if session.source != RecordingSource.AUTHORIZED_LIVE:
        return []
    call = two_phone.find(session.code)
    rows = {row.side: row for row in db.scalars(
        select(CallParticipant).where(CallParticipant.live_session_id == session.id))}
    out = []
    for side in two_phone.SIDES:
        if (row := rows.get(side)) is None:
            continue
        phone = call.phones[side] if call and not call.over else None
        levels = phone.track.levels() if phone else []
        out.append(PhoneOut(
            side=side, joined_at=row.joined_at,
            state=phone.state() if phone else "left" if row.joined_at else "not_joined",
            link=phone.link if phone else "new",
            speaking=bool(phone and phone.present and levels
                          and max(levels[-3:]) > two_phone.AUDIBLE),
            levels=[round(min(1.0, level * 5), 2) for level in levels],
            interruptions=phone.interruptions if phone else row.interruptions,
            missing_seconds=round(phone.track.missing / 16_000 + phone.dropped_seconds, 1)
            if phone else row.missing_seconds,
        ))
    return out


def describe(session: LiveFeedSession, user: User, alert_count: int) -> dict:
    monitor = live.find(session.code)
    recording = session.recording
    two_phones = session.source == RecordingSource.AUTHORIZED_LIVE
    heard = monitor.clock.read() if monitor else session.heard_seconds
    return {
        "code": session.code, "name": session.name, "state": _state(session, monitor),
        "kind": "two_phones" if two_phones else "prerecorded",
        "phones": _phones(session, object_session(session)),
        "telephone": session.telephone, "work": _work(monitor),
        "language": recording.language if recording else None,
        "recording_code": recording.code if recording else None,
        "started_by": session.started_by.full_name if session.started_by else None,
        "started_at": session.started_at, "ended_at": session.ended_at,
        "end_reason": session.end_reason, "error_message": session.error_message,
        # Nobody knows how long a call will be, so until it ends that is what was heard.
        "duration_seconds": heard if two_phones and monitor
        else recording.duration_seconds if recording else None,
        "heard_seconds": heard,
        "alert_count": alert_count, "can_control": live.can_control(session, user),
        "is_demo": session.is_demo,
    }


@router.get("/sources", response_model=LiveSources)
def sources(db: DbSession, user: Starter):
    settings = get_settings()
    scenarios = []
    for scenario in SCENARIOS:
        path = live.scenario_path(scenario)
        if path.is_file():
            with wave.open(str(path)) as audio:
                seconds = audio.getnframes() / audio.getframerate()
            scenarios.append(ScenarioOut(
                key=scenario.key, title=scenario.title, shows=scenario.shows,
                language=scenario.language,
                languages=list(scenario.languages or (scenario.language,)),
                two_channels=bool(scenario.sides),
                duration_seconds=round(seconds, 1),
            ))
    recordings = db.scalars(
        select(Recording).where(
            Recording.source == RecordingSource.UPLOAD, Recording.storage_name.is_not(None),
            Recording.duration_seconds <= settings.max_live_minutes * 60, scope.recordings(user),
        ).order_by(Recording.created_at.desc(), Recording.id.desc()).limit(MAX_LISTED)
    )
    return LiveSources(
        scenarios=scenarios,
        recordings=[
            LiveRecording(
                code=r.code, title=r.title, language=r.language, channel_layout=r.channel_layout,
                duration_seconds=r.duration_seconds, is_demo=r.is_demo,
            )
            for r in recordings
        ],
        max_minutes=settings.max_live_minutes, max_sessions=settings.max_live_sessions,
    )


@router.get("/load", response_model=LoadOut)
def current_load(db: DbSession, user: Monitoring):
    """Queues and delays of the models that serve all calls."""
    running = live.running()
    codes = dict(db.execute(
        select(Telephone.id, Telephone.code)
        .where(Telephone.id.in_([m.telephone_id for m in running]), scope.telephones(user))
    ).all())
    return LoadOut(
        speech=gpu.speech.load(), analysis=gpu.language.load(),
        recordings_waiting=pipeline.waiting(),
        calls=[
            CallLoad(
                code=m.code, telephone_code=codes.get(m.telephone_id),
                behind_seconds=m.behind_seconds, speech_delay=m.speech_delay,
                analysis_seconds=m.analysis_seconds, is_urgent=m.urgent,
            )
            for m in running if m.telephone_id in codes
        ],
        max_sessions=get_settings().max_live_sessions,
        **load.averages(db),
    )


@router.get("", response_model=LiveList)
def sessions(db: DbSession, user: Monitoring):
    options = (joinedload(LiveFeedSession.started_by), joinedload(LiveFeedSession.recording),
               joinedload(LiveFeedSession.telephone))
    newest = LiveFeedSession.started_at.desc(), LiveFeedSession.id.desc()
    is_active = LiveFeedSession.status == SessionStatus.ACTIVE
    active = db.scalars(select(LiveFeedSession).where(is_active, scope.sessions(user)).options(*options)
                        .order_by(*newest)).all()
    recent = db.scalars(select(LiveFeedSession).where(~is_active, scope.sessions(user)).options(*options)
                        .order_by(*newest).limit(RECENT)).all()
    shown = [s.recording.id for s in (*active, *recent) if s.recording]
    counts = dict(db.execute(
        select(Alert.recording_id, func.count()).where(Alert.recording_id.in_(shown))
        .group_by(Alert.recording_id)
    ).all())

    def rows(items):
        return [LiveRow(**describe(s, user, counts.get(s.recording.id, 0) if s.recording else 0))
                for s in items]

    return LiveList(active=rows(active), recent=rows(recent))


def _find(db: Session, user: User, code: str, *options) -> LiveFeedSession:
    session = db.scalar(
        select(LiveFeedSession).where(LiveFeedSession.code == code, scope.sessions(user))
        .options(*options)
        .execution_options(populate_existing=True)
    )
    if session is None:
        raise HTTPException(404, "No session has that ID.")
    return session


def _update(db: Session, code: str, user: User, lines_from: int = 0) -> LiveUpdate:
    monitor = live.find(code)  # before the database, so an ending session is never shown as failed
    session = _find(db, user, code, joinedload(LiveFeedSession.recording).options(
        selectinload(Recording.segments), selectinload(Recording.alerts),
        selectinload(Recording.analyses),
        selectinload(Recording.channels).undefer(SpeakerChannel.waveform),
    ))
    recording = session.recording
    alerts = recording.alerts if recording else []
    row = describe(session, user, len(alerts))
    if row["state"] == "failed" and session.status == SessionStatus.ACTIVE and monitor:
        row["state"] = "finishing"
    return LiveUpdate(
        **row,
        notice=recording.notice if recording else None,
        chunks_processed=session.chunks_processed,
        transcribing=bool(monitor and monitor.transcribing),
        analyzing=bool(monitor and monitor.analyzing),
        draft=monitor.draft if monitor else None,
        drafts=[DraftOut(side=c.side, text=c.draft) for c in monitor.channels if c.draft]
        if monitor else [],
        languages=languages.of_lines(recording.segments) if recording else [],
        lines_from=lines_from,
        lines=[
            line_out(s)
            for s in (recording.segments[lines_from:] if recording else [])
        ],
        alerts=[
            LiveAlert(
                category=a.category, priority=a.priority, status=a.status, alert_code=a.code,
                lines=a.evidence_lines or [], reasoning=a.reasoning,
                uncertainties=a.uncertainties, recommended_review=a.recommended_review,
                evidence=a.evidence, evidence_translation=a.evidence_translation,
                start_seconds=a.start_seconds, end_seconds=a.end_seconds,
                analysis_engine=a.analysis_engine, speakers=a.speakers or [],
                signs=a.signs or [],
            )
            for a in alerts
        ],
        readings=[
            Reading(
                heard_seconds=run.heard_seconds, engine=run.engine, note=run.note,
                failed=run.status == "failed",
                summary=run.summary, seconds=run.seconds, considered=run.considered,
                unclear=run.unclear or [],
                alert_codes=[item["alert_code"] for item in run.findings],
            )
            for run in (recording.analyses if recording else []) if run.heard_seconds is not None
        ],
    )


def _detail(db: Session, code: str, user: User) -> LiveDetail:
    update = _update(db, code, user)
    recording = _find(db, user, code).recording
    return LiveDetail(
        **update.model_dump(), waveform=recording.waveform if recording else None,
        channels=channels_out(recording) if recording else [],
    )


@router.post("", response_model=LiveDetail, status_code=201)
def start(body: LiveRequest, request: Request, db: DbSession, user: Starter):
    """Play one prerecorded conversation as if it were a call happening now."""
    if body.scenario:
        chosen = next((s for s in SCENARIOS if s.key == body.scenario), None)
    else:
        chosen = db.scalar(select(Recording).where(Recording.code == body.recording_code))
    visitor = None
    if body.visitor_recording_code:
        visitor = db.scalar(
            select(Recording).where(Recording.code == body.visitor_recording_code))
    if chosen is None or (body.visitor_recording_code and visitor is None):
        raise HTTPException(404, "That audio does not exist.")
    for used in (chosen, visitor):
        if isinstance(used, Recording) and not scope.covers(user, used.facility_id):
            raise scope.not_found(db, request, user, Recording, [used.code])
    phone = telephones.reachable(db, request, user, body.telephone_code)
    session = None
    with officer_step(db, request, user, "live", body.scenario or body.recording_code):
        if visitor:
            source = live.from_recordings(chosen, visitor)
        else:
            source = (live.from_scenario if body.scenario else live.from_recording)(chosen)
        session = live.start(db, request, user, source, phone)
    return _detail(db, session.code, user)


# --- Calls between two phones ---------------------------------------------------------

@router.post("/calls", response_model=LiveDetail, status_code=201)
def start_call(body: PhoneCallRequest, request: Request, db: DbSession, user: Starter):
    """Open a call on a station and wait for the two phones."""
    phone = telephones.reachable(db, request, user, body.telephone_code)
    session = None
    with officer_step(db, request, user, "live", phone.code):
        session = two_phone.start(db, request, user, phone)
    return _detail(db, session.code, user)


def _joining(call: two_phone.PhoneCall) -> JoiningOut:
    port = get_settings().phone_port

    pages = [f"https://{address}:{port}" for address in phone_door.addresses()]

    def place(side: Side) -> JoiningPlace:
        phone = call.phones[side]
        if not phone.free:
            return JoiningPlace(state=phone.state(), seconds_left=None, qr=[])
        # The token stands after the #, so that no browser sends it along as an address.
        codes = [qr.matrix(f"{page}/{side.value}#{phone.token}") for page in pages]
        return JoiningPlace(
            state=phone.state(), seconds_left=round(phone.expires - time.monotonic()),
            qr=[["".join("01"[dark] for dark in row) for row in code] for code in codes])

    prison = call.phones[Side.PRISON]
    return JoiningOut(
        pages=pages, visitor=place(Side.VISITOR), prison=place(Side.PRISON),
        prison_link=(f"https://localhost:{port}/prison#{prison.token}" if prison.free else None),
    )


@router.get("/{code}/joining", response_model=JoiningOut)
def joining(code: str, request: Request, db: DbSession, user: Monitoring):
    """How the two phones join. Only for whoever may control this call."""
    session, call = _find(db, user, code), None
    with officer_step(db, request, user, "live", code):
        call = two_phone.controlled(session, user)
    return _joining(call)


@router.post("/{code}/joining/{side}", response_model=JoiningOut)
def reopen(code: str, side: Side, request: Request, db: DbSession, user: Monitoring):
    """Let another phone join on one side. The phone that was there loses its place."""
    if side not in two_phone.SIDES:
        raise HTTPException(422, "Choose the prison side or the visitor side.")
    session, call = _find(db, user, code), None
    with officer_step(db, request, user, "live", code):
        call = two_phone.reopen(db, request, session, user, side)
    return _joining(call)


@router.get("/{code}/sound")
def listen(
    code: str, request: Request, db: DbSession, user: Monitoring,
    start: Annotated[float, Query(ge=0, le=100_000)],
    seconds: Annotated[float, Query(gt=0, le=30)] = 2,
):
    """The sound of a call in progress. Afterwards the stored recording has it."""
    _find(db, user, code)
    call = two_phone.find(code)
    if call is None or call.monitor is None:
        raise HTTPException(404, "This call has no live sound.")
    if user.id not in call.listeners:
        call.listeners.add(user.id)
        audit.record(db, request, "live.listened", user_id=user.id, entity_type="live",
                     entity_id=code, detail={"at_seconds": round(call.seconds or 0, 1)})
        db.commit()
    return Response(two_phone.sound(call, start, seconds), media_type="audio/wav",
                    headers={"X-Call-Seconds": f"{call.seconds:.2f}"})


@router.get("/{code}", response_model=LiveDetail)
def read(code: str, request: Request, db: DbSession, user: Monitoring):
    detail = _detail(db, code, user)
    audit.record(db, request, "live.viewed", user_id=user.id, entity_type="live", entity_id=code)
    db.commit()
    return detail


def _control(step, code: str, request: Request, db: Session, user: User) -> LiveDetail:
    session = _find(db, user, code)
    if session.source == RecordingSource.AUTHORIZED_LIVE:
        if step is not live.stop:
            raise HTTPException(409, "People are talking on this call, so it cannot be paused.")
        step = two_phone.end
    with officer_step(db, request, user, "live", code):
        step(db, request, session, user)
    if monitor := live.find(code):
        monitor.touch()
    return _detail(db, code, user)


@router.post("/{code}/pause", response_model=LiveDetail)
def pause(code: str, request: Request, db: DbSession, user: Monitoring):
    return _control(live.pause, code, request, db, user)


@router.post("/{code}/resume", response_model=LiveDetail)
def resume(code: str, request: Request, db: DbSession, user: Monitoring):
    return _control(live.resume, code, request, db, user)


@router.post("/{code}/stop", response_model=LiveDetail)
def stop(code: str, request: Request, db: DbSession, user: Monitoring):
    return _control(live.stop, code, request, db, user)


# --- Live updates ---------------------------------------------------------------------

def _update_for(cookies: dict[str, str], code: str, lines_from: int) -> LiveUpdate:
    """Checks the sign-in again for every message, so signing out ends the stream as well."""
    with SessionLocal() as db:
        user = find_session(db, cookies).user
        allow(user, *NEEDED)
        return _update(db, code, user, lines_from)


def _version(code: str) -> int | None:
    """Changes whenever viewers should be told something. None: nothing is going on any more."""
    following = two_phone.find(code) or live.find(code)
    return following.version if following else None


@router.websocket("/{code}/stream")
async def stream(websocket: WebSocket, code: str):
    """Sends an update whenever something changes, until the session has ended."""
    # Browsers do not apply the same-origin rule to WebSockets, so it is applied here.
    origin = websocket.headers.get("origin")
    if origin and origin not in get_settings().origins:
        await websocket.close(1008)
        return
    try:
        update = await run_in_threadpool(_update_for, websocket.cookies, code, 0)
    except HTTPException:
        await websocket.close(1008)
        return
    await websocket.accept()

    # Viewers never send anything. This only notices when one leaves.
    left = asyncio.ensure_future(websocket.receive())
    sent = 0
    try:
        while True:
            version = _version(code)
            update = await run_in_threadpool(_update_for, websocket.cookies, code, sent)
            await websocket.send_json(update.model_dump(mode="json"))
            sent += len(update.lines)
            if update.state in ("ended", "failed"):
                break
            until = time.monotonic() + REFRESH_SECONDS
            while version is not None and _version(code) == version and time.monotonic() < until:
                await asyncio.wait({left}, timeout=PUSH_SECONDS)
                if left.done():
                    return
        await websocket.close()
    except HTTPException:
        await websocket.close(1008)
    except (WebSocketDisconnect, RuntimeError):
        pass  # the viewer left while a message was on its way
    finally:
        left.cancel()
