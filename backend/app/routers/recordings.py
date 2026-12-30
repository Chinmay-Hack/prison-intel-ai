"""Upload recordings, follow their processing, and read or play the result."""

import re
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload, undefer
from starlette.datastructures import UploadFile

from app.core import crypto
from app.core.config import get_settings
from app.core.permissions import Permission
from app.deps import DbSession, local_midnight, require
from app.models import (
    Alert, Category, ChannelLayout, Facility, LiveFeedSession, Recording, RecordingSource, RecordingStatus,
    SpeakerChannel, Telephone, TranscriptSegment, User,
)
from app.schemas import (
    AnalysisOut, ChannelOut, FindingOut, RecordingAlert, RecordingDetail, RecordingPage, RecordingRow,
    TranscriptLine, UploadRules,
)
from app.services import audit, languages, pipeline, scope, search, telephones
from app.services.audio_files import SUPPORTED_EXTENSIONS, AudioRejected, store_upload
from app.services.speech import LANGUAGES

router = APIRouter(prefix="/api/recordings", tags=["recordings"])

Reader = Annotated[User, Depends(require(Permission.TRANSCRIPTS_VIEW))]
Uploader = Annotated[User, Depends(require(Permission.RECORDINGS_UPLOAD))]

IN_PROGRESS = (RecordingStatus.QUEUED, RecordingStatus.PROCESSING)
# Room for the form fields and multipart boundaries around the file.
FORM_OVERHEAD = 64 * 1024


class UploadForm(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    telephone_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32)] = ""
    language: Literal["auto", "kn", "en", "hi"] = "auto"
    # Empty: as declared for the telephone, or unknown.
    channel_layout: Literal["", "prison_first", "visitor_first", "mixed"] = ""
    authorization_reference: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)
    ]
    is_demo: bool = Field(description="Fictional test audio, shown as DEMO DATA")


def _row_fields(recording: Recording) -> dict:
    return {
        "code": recording.code, "title": recording.title, "source": recording.source,
        "status": recording.status, "stage": recording.stage, "progress": recording.progress,
        "error_message": recording.error_message, "location": recording.location,
        "telephone": recording.telephone, "recorded_at": recording.recorded_at,
        "session_code": recording.live_session.code if recording.live_session else None,
        "language": recording.language, "duration_seconds": recording.duration_seconds,
        "size_bytes": recording.size_bytes,
        "uploaded_by": recording.uploaded_by.full_name if recording.uploaded_by else None,
        "created_at": recording.created_at, "has_audio": recording.storage_name is not None,
        "is_demo": recording.is_demo,
        "alerts": [
            RecordingAlert(code=a.code, category=a.category, priority=a.priority, status=a.status)
            for a in recording.alerts
        ],
    }


ROW_OPTIONS = (
    joinedload(Recording.uploaded_by), joinedload(Recording.telephone),
    joinedload(Recording.live_session), selectinload(Recording.alerts),
)


@router.get("/upload-rules", response_model=UploadRules)
def upload_rules(_: Uploader):
    settings = get_settings()
    return UploadRules(
        extensions=list(SUPPORTED_EXTENSIONS), max_mb=settings.max_upload_mb,
        max_minutes=settings.max_audio_minutes, languages=LANGUAGES,
    )


def _save(db: Session, request: Request, user: User, form: UploadForm, file: UploadFile):
    phone = telephones.find(db, form.telephone_code) if form.telephone_code else None
    if form.telephone_code and phone is None:
        raise HTTPException(422, "No telephone has that station ID.")
    if not scope.covers(user, phone.facility_id if phone else None):
        raise HTTPException(422, "Choose a telephone of a facility you work in.")
    try:
        stored = store_upload(file.file)
    except AudioRejected as error:
        audit.record(db, request, "recording.rejected", user_id=user.id, success=False,
                     detail={"reason": str(error)})
        db.commit()
        raise HTTPException(422, str(error)) from error

    recording = Recording(
        code=stored.storage_name[:32],  # replaced below, once the database has numbered it
        title=form.title, location=form.location or (phone.location if phone else ""),
        facility=phone.prison if phone else "", telephone=phone, source=RecordingSource.UPLOAD,
        status=RecordingStatus.QUEUED,
        language=None if form.language == "auto" else form.language,
        channel_layout=(ChannelLayout(form.channel_layout) if form.channel_layout
                        else phone.channel_layout if phone else None),
        duration_seconds=stored.duration_seconds, storage_name=stored.storage_name,
        original_filename=(file.filename or "")[:255] or None, mime_type=stored.mime_type,
        size_bytes=stored.size_bytes, sha256=stored.sha256,
        authorization_reference=form.authorization_reference,
        uploaded_by_id=user.id, is_demo=form.is_demo,
    )
    try:
        db.add(recording)
        db.flush()
        recording.code = f"REC-{recording.created_at.year}-{recording.id:04d}"
        audit.record(
            db, request, "recording.uploaded", user_id=user.id,
            entity_type="recording", entity_id=recording.code,
            detail={"authorization": form.authorization_reference, "sha256": stored.sha256,
                    "telephone": phone.code if phone else None,
                    "size_bytes": stored.size_bytes},
        )
        db.commit()
    except Exception:
        (get_settings().audio_dir / stored.storage_name).unlink(missing_ok=True)
        raise
    pipeline.submit(recording.id)
    return RecordingRow(**_row_fields(recording))


@router.post("", response_model=RecordingRow, status_code=202)
async def upload_recording(request: Request, db: DbSession, user: Uploader):
    """Multipart form: file, title, authorization_reference, is_demo, location, language.

    The form is read here and not declared as a parameter, because FastAPI would otherwise
    accept the whole file before checking who is sending it.
    """
    limit = get_settings().max_upload_mb
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise HTTPException(411, "The upload must state its size.")
    if int(length) > limit * 1024 * 1024 + FORM_OVERHEAD:
        raise HTTPException(413, f"This file is larger than {limit} MB.")

    async with request.form(max_files=1, max_fields=10) as data:
        file = data.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "Choose an audio file to upload.")
        try:
            form = UploadForm.model_validate(
                {key: value for key, value in data.items() if key != "file"}
            )
        except ValidationError as error:
            fields = ", ".join(str(item["loc"][0]).replace("_", " ") for item in error.errors())
            raise HTTPException(422, f"Check these details: {fields}.") from error
        return await run_in_threadpool(_save, db, request, user, form, file)


def _matching(
    db: Session, user: User, q: str, status: RecordingStatus | None, language: str | None,
    flagged: bool | None, telephone: str | None,
) -> Select:
    statement = select(Recording).where(scope.recordings(user))
    if status:
        statement = statement.where(Recording.status == status)
    if language:
        statement = statement.where(Recording.language == language)
    if flagged is not None:
        has_alert = Recording.alerts.any()
        statement = statement.where(has_alert if flagged else ~has_alert)
    if telephone:
        statement = statement.where(Recording.telephone.has(Telephone.code == telephone))
    if term := q.strip():
        def contains(column):
            return column.icontains(term, autoescape=True)

        statement = statement.where(or_(
            contains(Recording.code), contains(Recording.title), contains(Recording.location),
            Recording.telephone.has(contains(Telephone.code)),
            Recording.live_session.has(contains(LiveFeedSession.code)),
            Recording.id.in_(search.recordings_saying(db, term)),
        ))
    return statement


@router.get("", response_model=RecordingPage)
def list_recordings(
    db: DbSession,
    user: Reader,
    q: Annotated[str, Query(max_length=120)] = "",
    status: RecordingStatus | None = None,
    language: Literal["kn", "en", "hi"] | None = None,
    flagged: Annotated[bool | None, Query(description="Only with, or without, alerts")] = None,
    source: RecordingSource | None = None,
    telephone: Annotated[str | None, Query(max_length=32, description="Station ID")] = None,
    facility: Annotated[str | None, Query(max_length=32, description="Facility ID")] = None,
    category: Annotated[Category | None, Query(description="With an alert of this kind")] = None,
    start: Annotated[date | None, Query(description="First day of the call, local time")] = None,
    end: Annotated[date | None, Query(description="Last day of the call, local time")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
):
    statement = _matching(db, user, q, status, language, flagged, telephone)
    if facility:
        statement = statement.where(Recording.facility_id.in_(
            select(Facility.id).where(Facility.code == facility)))
    if category:
        statement = statement.where(Recording.alerts.any(Alert.category == category))
    if start:
        statement = statement.where(Recording.recorded_at >= local_midnight(start))
    if end:
        statement = statement.where(Recording.recorded_at < local_midnight(end + timedelta(days=1)))
    if source:
        statement = statement.where(Recording.source == source)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    waiting = db.scalar(
        select(func.count()).select_from(Recording).where(
            Recording.status.in_(IN_PROGRESS), scope.recordings(user))
    )
    rows = db.scalars(
        statement.options(*ROW_OPTIONS)
        .order_by(Recording.created_at.desc(), Recording.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )
    return RecordingPage(
        items=[RecordingRow(**_row_fields(recording)) for recording in rows],
        total=total or 0, page=page, page_size=page_size, in_progress=waiting or 0,
    )


def channels_out(recording: Recording) -> list[ChannelOut]:
    return [
        ChannelOut(side=c.side, attribution=c.attribution, note=c.note, waveform=c.waveform)
        for c in recording.channels
    ]


def line_out(s: TranscriptSegment) -> TranscriptLine:
    return TranscriptLine(
        position=s.position, start_seconds=s.start_seconds, end_seconds=s.end_seconds,
        speaker=s.speaker, language=s.language, written_in=languages.written_in(s.text),
        text=s.text, translation=s.translation,
    )


def _cited_lines(alert: Alert, recording: Recording) -> list[int]:
    if alert.evidence_lines is not None:
        return alert.evidence_lines
    # Demo records only store times, so take the lines whose text is part of the quote.
    return [
        segment.position for segment in recording.segments
        if segment.start_seconds < alert.end_seconds and segment.end_seconds > alert.start_seconds
        and segment.text in alert.evidence
    ]


@router.get("/{code}", response_model=RecordingDetail)
def get_recording(code: str, request: Request, db: DbSession, user: Reader):
    recording = scope.find(
        db, request, user, Recording, code, *ROW_OPTIONS, selectinload(Recording.segments),
        selectinload(Recording.analyses), undefer(Recording.waveform),
        selectinload(Recording.channels).undefer(SpeakerChannel.waveform),
    )
    audit.record(db, request, "recording.viewed", user_id=user.id,
                 entity_type="recording", entity_id=recording.code)
    db.commit()

    latest = recording.analyses[-1] if recording.analyses else None
    return RecordingDetail(
        **_row_fields(recording),
        summary=recording.summary, notice=recording.notice,
        speech_model=recording.speech_model, processing_seconds=recording.processing_seconds,
        original_filename=recording.original_filename,
        authorization_reference=recording.authorization_reference,
        waveform=recording.waveform,
        lines=[
            line_out(s)
            for s in recording.segments
        ],
        channels=channels_out(recording),
        languages=languages.of_lines(recording.segments),
        findings=[
            FindingOut(
                category=a.category, priority=a.priority, status=a.status, alert_code=a.code,
                lines=_cited_lines(a, recording), reasoning=a.reasoning,
                uncertainties=a.uncertainties, recommended_review=a.recommended_review,
                speakers=a.speakers or [], signs=a.signs or [],
            )
            for a in recording.alerts
        ],
        analysis=AnalysisOut(
            engine=latest.engine, failed=latest.status == "failed",
            prompt_version=latest.prompt_version, note=latest.note, seconds=latest.seconds,
            created_at=latest.created_at, considered=latest.considered,
            unclear=latest.unclear or [],
        ) if latest else None,
    )


@router.get("/{code}/audio")
def play_audio(code: str, request: Request, db: DbSession, user: Reader):
    recording = scope.find(db, request, user, Recording, code)
    if recording.storage_name is None:
        raise HTTPException(404, "This recording has no audio file.")
    path = get_settings().audio_dir / recording.storage_name
    if not path.is_file():
        raise HTTPException(404, "The audio file is missing from storage.")
    # A player asks for the file in many small parts. Log the first one, not every seek.
    if request.headers.get("range", "bytes=0-").startswith("bytes=0-"):
        audit.record(db, request, "recording.audio_opened", user_id=user.id,
                     entity_type="recording", entity_id=recording.code)
        db.commit()
    # The file is encrypted on disk and only decrypted on its way to the player.
    size = crypto.file_size(path)
    start, end = _wanted_bytes(request.headers.get("range"), size)
    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start)}
    if request.headers.get("range"):
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
    return StreamingResponse(
        crypto.read_range(path, start, end), status_code=206 if "Content-Range" in headers else 200,
        media_type=recording.mime_type, headers=headers,
    )


def _wanted_bytes(header: str | None, size: int) -> tuple[int, int]:
    """First byte and the byte after the last, from a header such as "bytes=100-"."""
    if not header:
        return 0, size
    found = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if found and any(found.groups()):
        first, last = found.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(size, int(last) + 1) if first and last else size
        if start < end:
            return start, end
    raise HTTPException(416, "That part of the audio does not exist.",
                        headers={"Content-Range": f"bytes */{size}"})


@router.post("/{code}/process", response_model=RecordingRow, status_code=202)
def process_again(code: str, request: Request, db: DbSession, user: Uploader):
    """Retry a failed recording, or analyze a finished transcript again.

    Existing alerts are kept. A new alert is only added for a passage no alert covers yet.
    """
    recording = scope.find(db, request, user, Recording, code, *ROW_OPTIONS)
    if recording.status in IN_PROGRESS:
        raise HTTPException(409, "This recording is already being processed.")
    if recording.content_deleted_at:
        raise HTTPException(409, "This conversation was deleted under the retention policy.")
    if recording.status == RecordingStatus.FAILED and recording.storage_name is None:
        raise HTTPException(409, "This demo record has no audio file, so it cannot be processed.")
    audit.record(
        db, request, "recording.reprocessed", user_id=user.id,
        entity_type="recording", entity_id=recording.code,
        detail={"previous_status": recording.status.value},
    )
    recording.status = RecordingStatus.QUEUED
    recording.error_message = None
    db.commit()
    pipeline.submit(recording.id)
    return RecordingRow(**_row_fields(recording))
