"""Relational schema for Prison Intel AI."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, Column, Enum, Float, ForeignKey, Index, Integer,
    String, Table, Text, UniqueConstraint, event, select,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.crypto import SealedJSON, SealedText
from app.db import Base, UTCDateTime, utcnow


class Category(StrEnum):
    """The seven PS-07 detection categories."""

    THREATENING_STATEMENT = "threatening_statement"
    ABUSIVE_LANGUAGE = "abusive_language"
    INTIMIDATION_COERCION = "intimidation_coercion"
    PLANNED_VIOLENCE = "planned_violence"
    ESCAPE_DISCUSSION = "escape_discussion"
    PROHIBITED_ACTIVITY = "prohibited_activity"
    EMERGENCY_DISTRESS = "emergency_distress"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"


class RecordingStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class RecordingSource(StrEnum):
    UPLOAD = "upload"
    SIMULATED_LIVE = "simulated_live"
    AUTHORIZED_LIVE = "authorized_live"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    ENDED = "ended"
    FAILED = "failed"


class ActionType(StrEnum):
    CREATED = "created"
    ACKNOWLEDGED = "acknowledged"
    ASSIGNED = "assigned"
    REMARK_ADDED = "remark_added"
    ESCALATED = "escalated"
    REVIEWED = "reviewed"
    RESOLVED = "resolved"
    REOPENED = "reopened"
    UPDATED = "updated"  # the system added evidence before anybody had reviewed the alert
    LINKED = "linked"
    UNLINKED = "unlinked"


class Verdict(StrEnum):
    """What an officer concluded about the concern. Never a statement about a person's guilt."""

    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    UNCLEAR = "unclear"


class IncidentStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


class IncidentEventType(StrEnum):
    CREATED = "created"
    ALERT_LINKED = "alert_linked"
    ALERT_UNLINKED = "alert_unlinked"
    OFFICERS_CHANGED = "officers_changed"
    REMARK_ADDED = "remark_added"
    STARTED = "started"
    CLOSURE_REQUESTED = "closure_requested"
    RETURNED = "returned"  # the superintendent wants further investigation
    RESOLVED = "resolved"
    REOPENED = "reopened"


def enum_column(enum_cls: type[StrEnum]) -> Enum:
    """Store enums as text with a CHECK constraint, which works on PostgreSQL and SQLite."""
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        length=32,
        name=f"ck_{enum_cls.__name__.lower()}",
        values_callable=lambda cls: [member.value for member in cls],
    )


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    label: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(255), default="")


user_facilities = Table(
    "user_facilities", Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("facility_id", ForeignKey("facilities.id"), primary_key=True),
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # What officers fill in about themselves, on their profile page.
    designation: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(SealedText)
    phone: Mapped[str | None] = mapped_column(SealedText)
    # A small JPEG in base64. Loaded only when somebody asks for it.
    photo: Mapped[str | None] = mapped_column(SealedText, deferred=True)
    photo_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    # True: works in every facility. Otherwise only in `facilities`. See services/scope.py.
    all_facilities: Mapped[bool | None] = mapped_column(Boolean, default=False)
    # Set when an administrator chose the password. Nothing else works until it is changed.
    must_change_password: Mapped[bool | None] = mapped_column(Boolean, default=False)

    role: Mapped[Role] = relationship(lazy="joined")
    facilities: Mapped[list["Facility"]] = relationship(
        secondary=user_facilities, order_by="Facility.name"
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))

    user: Mapped[User] = relationship(lazy="joined")


class Side(StrEnum):
    """Which end of the telephone line a voice came from. It says nothing about who is speaking."""

    PRISON = "prison"
    VISITOR = "visitor"
    SPEAKER_1 = "speaker_1"  # told apart by voice in a mixed recording, so the side is unknown
    SPEAKER_2 = "speaker_2"
    UNKNOWN = "unknown"


class ChannelLayout(StrEnum):
    """How the two people on a call are stored in the audio, as declared by its source."""

    PRISON_FIRST = "prison_first"  # channel 1 is the prison side, channel 2 the visitor side
    VISITOR_FIRST = "visitor_first"
    MIXED = "mixed"  # both people on one channel


class AudioSource(StrEnum):
    """Where a telephone's audio comes from. Only the simulated feed can be used so far."""

    SIMULATED = "simulated"
    SIP = "sip"
    PBX = "pbx"
    RECORDING_SYSTEM = "recording_system"


class SchemaMigration(Base):
    """Data changes that ran once on this database. See app/migrations.py."""

    __tablename__ = "schema_migrations"

    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Facility(Base):
    """A prison. Its telephones belong to it."""

    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # FAC-001
    name: Mapped[str] = mapped_column(String(120), unique=True)
    place: Mapped[str] = mapped_column(String(160), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Telephone(Base):
    """A call station in a prison. It names a place, never the person who uses it."""

    __tablename__ = "telephones"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The station ID, for example PHONE-001. Stored in capitals and never changed or reused.
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    # The facility, and its name as shown and searched. services/facilities.py keeps them equal.
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"), index=True)
    prison: Mapped[str] = mapped_column(String(120), index=True)
    block: Mapped[str] = mapped_column(String(80), index=True)
    station_number: Mapped[str] = mapped_column(String(20))
    # What a visitor types in to join a call here, and the digest it is found by. Both are unique.
    access_number: Mapped[str | None] = mapped_column(SealedText)
    access_digest: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    location: Mapped[str] = mapped_column(String(160), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Null on stations from before this could be chosen: simulated, layout as the audio says.
    audio_source: Mapped[AudioSource | None] = mapped_column(enum_column(AudioSource))
    channel_layout: Mapped[ChannelLayout | None] = mapped_column(enum_column(ChannelLayout))
    # In this prototype the feed is simulated, so an officer switches it. No line is connected.
    feed_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    feed_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Monitoring needs an approval, and the approval needs a reference.
    monitoring_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    authorization_reference: Mapped[str] = mapped_column(String(120), default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LiveFeedSession(Base):
    __tablename__ = "live_feed_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    source: Mapped[RecordingSource] = mapped_column(enum_column(RecordingSource))
    # Who approved this source, and under which order. A session cannot exist without it.
    authorization_reference: Mapped[str] = mapped_column(String(120))
    status: Mapped[SessionStatus] = mapped_column(enum_column(SessionStatus), index=True)
    chunks_processed: Mapped[int] = mapped_column(Integer, default=0)
    started_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Set while an active session stands still.
    paused_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # How much of the audio has been heard so far.
    heard_seconds: Mapped[float | None] = mapped_column(Float)
    end_reason: Mapped[str | None] = mapped_column(String(20))  # see EndReason in schemas.py
    error_message: Mapped[str | None] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    telephone_id: Mapped[int | None] = mapped_column(ForeignKey("telephones.id"), index=True)
    # Where the call took place. It stays, even when the telephone moves to another facility.
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"), index=True)

    telephone: Mapped[Telephone | None] = relationship()
    started_by: Mapped[User | None] = relationship()
    # The conversation this session wrote. Older demo sessions have none.
    recording: Mapped["Recording | None"] = relationship(back_populates="live_session")


class CallParticipant(Base):
    """One end of a call between two phones. It records a role and times, never a person."""

    __tablename__ = "call_participants"
    __table_args__ = (UniqueConstraint("live_session_id", "side", name="uq_participant_side"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    live_session_id: Mapped[int] = mapped_column(
        ForeignKey("live_feed_sessions.id", ondelete="CASCADE"))
    side: Mapped[Side] = mapped_column(enum_column(Side))
    links_issued: Mapped[int] = mapped_column(Integer, default=1)
    # Joining needs a tap below the notice that the call is recorded and monitored.
    joined_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    left_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    interruptions: Mapped[int] = mapped_column(Integer, default=0)
    missing_seconds: Mapped[float] = mapped_column(Float, default=0)  # sound that never arrived


class Recording(Base):
    __tablename__ = "recordings"
    __table_args__ = (CheckConstraint("duration_seconds >= 0", name="ck_recordings_duration"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    source: Mapped[RecordingSource] = mapped_column(enum_column(RecordingSource))
    status: Mapped[RecordingStatus] = mapped_column(enum_column(RecordingStatus), index=True)
    facility: Mapped[str] = mapped_column(String(120), default="")
    location: Mapped[str] = mapped_column(String(120), default="")
    language: Mapped[str | None] = mapped_column(String(8), index=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    # File facts. storage_name is a server-generated name, never the client's filename.
    storage_name: Mapped[str | None] = mapped_column(String(120), unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    mime_type: Mapped[str | None] = mapped_column(String(80))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))

    # Processing facts
    speech_model: Mapped[str | None] = mapped_column(String(80))
    processing_seconds: Mapped[float | None] = mapped_column(Float)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error_message: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(SealedText)
    stage: Mapped[str | None] = mapped_column(String(20))  # set only while processing
    progress: Mapped[float | None] = mapped_column(Float)  # 0 to 1 within the stage
    notice: Mapped[str | None] = mapped_column(Text)  # something the reader should know
    # Loudness outline for the waveform, so the browser need not decode the whole file.
    waveform: Mapped[list[float] | None] = mapped_column(JSON, deferred=True)
    # Who approved the use of this recording, as stated by the person who uploaded it.
    authorization_reference: Mapped[str | None] = mapped_column(String(120))

    # The station the call was made from. Null when it is not known.
    telephone_id: Mapped[int | None] = mapped_column(ForeignKey("telephones.id"), index=True)
    # Decides who may see this. Set from the telephone when the record is made, then kept.
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"), index=True)
    # How the two people are stored. Null when nobody declared it, so who speaks is unknown.
    channel_layout: Mapped[ChannelLayout | None] = mapped_column(enum_column(ChannelLayout))
    # Set when the retention rule removed the audio and the text.
    content_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    live_session_id: Mapped[int | None] = mapped_column(ForeignKey("live_feed_sessions.id"))
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    telephone: Mapped[Telephone | None] = relationship()
    uploaded_by: Mapped[User | None] = relationship()
    live_session: Mapped[LiveFeedSession | None] = relationship(back_populates="recording")
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="recording", order_by="TranscriptSegment.position",
        cascade="all, delete-orphan",
    )
    alerts: Mapped[list["Alert"]] = relationship(
        back_populates="recording", order_by="Alert.start_seconds"
    )
    channels: Mapped[list["SpeakerChannel"]] = relationship(
        back_populates="recording", order_by="SpeakerChannel.position",
        cascade="all, delete-orphan",
    )
    analyses: Mapped[list["ConversationAnalysis"]] = relationship(
        back_populates="recording", order_by="ConversationAnalysis.id",
        cascade="all, delete-orphan",
    )


class SpeakerChannel(Base):
    """One end of a call. A call with separate channels has two, a mixed recording has one."""

    __tablename__ = "speaker_channels"
    __table_args__ = (
        UniqueConstraint("recording_id", "position", name="uq_channel_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)  # the channel's place in the audio file
    side: Mapped[Side] = mapped_column(enum_column(Side))
    # "source_channel", "voice_separation" or "none": how lines of this channel get a speaker.
    attribution: Mapped[str] = mapped_column(String(20))
    waveform: Mapped[list[float] | None] = mapped_column(JSON, deferred=True)
    note: Mapped[str | None] = mapped_column(Text)

    recording: Mapped[Recording] = relationship(back_populates="channels")


class AudioSegment(Base):
    """One piece of audio that was worked on, so that nothing can go missing unnoticed."""

    __tablename__ = "audio_segments"
    __table_args__ = (
        Index("ix_audio_segments_recording", "recording_id", "channel", "start_seconds"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"))
    channel: Mapped[int] = mapped_column(Integer)
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    lines: Mapped[int] = mapped_column(Integer)  # transcript lines it gave; 0 means no speech
    work_seconds: Mapped[float] = mapped_column(Float)  # waiting for the graphics card included
    delay_seconds: Mapped[float] = mapped_column(Float)  # between hearing it and having the text
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint("recording_id", "position", name="uq_segment_position"),
        CheckConstraint("end_seconds >= start_seconds", name="ck_segment_times"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    # A Side, or a hand-written label on seeded demo records. Null when it is not known.
    speaker: Mapped[str | None] = mapped_column(String(40))
    channel: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str | None] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(SealedText)
    # How sure the speech model was of the words, 0 to 1. Null on lines written by hand.
    clarity: Mapped[float | None] = mapped_column(Float)
    translation: Mapped[str | None] = mapped_column(SealedText)

    recording: Mapped[Recording] = relationship(back_populates="segments")


@event.listens_for(Recording, "before_insert")
@event.listens_for(LiveFeedSession, "before_insert")
def _remember_facility(_mapper, connection, record) -> None:
    if record.facility_id is None and record.telephone_id is not None:
        record.facility_id = connection.scalar(
            select(Telephone.facility_id).where(Telephone.id == record.telephone_id))


class ConversationAnalysis(Base):
    """One run of an analysis engine over a transcript, including what it decided not to flag."""

    __tablename__ = "conversation_analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(
        ForeignKey("recordings.id", ondelete="CASCADE"), index=True
    )
    engine: Mapped[str] = mapped_column(String(80))
    # "completed" or "failed". Null on runs made before failures were stored.
    status: Mapped[str | None] = mapped_column(String(20))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    # Measured cost and evidence checks of a local run. See services/analysis/ollama.py.
    details: Mapped[dict | None] = mapped_column(JSON)
    summary: Mapped[str | None] = mapped_column(SealedText)
    # [{category, priority, lines, reasoning, uncertainties, alert_code}]
    findings: Mapped[list[dict]] = mapped_column(SealedJSON, default=list)
    # [{lines, reason}]: strong wording that was looked at and not flagged
    considered: Mapped[list[dict]] = mapped_column(SealedJSON, default=list)
    # [{category, lines, reason}]: possible concerns without enough evidence, so no alert.
    # Null on runs made before this list existed.
    unclear: Mapped[list[dict] | None] = mapped_column(SealedJSON)
    # Audio heard when a live conversation was read. Null when the whole recording was read.
    heard_seconds: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(Text)
    seconds: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    recording: Mapped[Recording] = relationship(back_populates="analyses")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_status_priority", "status", "priority"),
        Index("ix_alerts_category_created", "category", "created_at"),
        CheckConstraint("end_seconds >= start_seconds", name="ck_alert_times"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), index=True)
    category: Mapped[Category] = mapped_column(enum_column(Category))
    priority: Mapped[Priority] = mapped_column(enum_column(Priority))
    status: Mapped[AlertStatus] = mapped_column(
        enum_column(AlertStatus), default=AlertStatus.PENDING
    )

    evidence: Mapped[str] = mapped_column(SealedText)
    evidence_translation: Mapped[str | None] = mapped_column(SealedText)
    start_seconds: Mapped[float] = mapped_column(Float)
    end_seconds: Mapped[float] = mapped_column(Float)
    # Exact transcript lines quoted as evidence. Null on demo records, which only have times.
    evidence_lines: Mapped[list[int] | None] = mapped_column(JSON)
    # Who said the evidence: one or two sides, for example ["prison"]. Null when not known.
    speakers: Mapped[list[str] | None] = mapped_column(JSON)
    reasoning: Mapped[str] = mapped_column(SealedText)
    uncertainties: Mapped[list[str]] = mapped_column(SealedJSON, default=list)
    # What an officer should listen for or check. Null on alerts raised before this existed.
    recommended_review: Mapped[str | None] = mapped_column(Text)
    # What in the conversation points to indirect talk, for example ["contradiction"]. See
    # analysis/schema.py. Null on alerts raised before this existed.
    signs: Mapped[list[str] | None] = mapped_column(JSON)
    # What wrote the observation: a model name, "emergency-phrases", or "demo-seed".
    analysis_engine: Mapped[str] = mapped_column(String(80))
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True)

    # Where the observation came from. All null on alerts raised before these existed.
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    analyzed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # The model's own rating, 0 to 1. Not a probability: it was never calibrated.
    model_confidence: Mapped[float | None] = mapped_column(Float)
    transcription_clarity: Mapped[float | None] = mapped_column(Float)
    # "whole", "so_far" (the call was still going on) or "stopped_early".
    context_completeness: Mapped[str | None] = mapped_column(String(20))
    # Transcript lines just before the evidence.
    context_lines: Mapped[list[int] | None] = mapped_column(JSON)

    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    # The officer's current conclusion. Cleared when the alert is reopened; see `findings`.
    verdict: Mapped[Verdict | None] = mapped_column(enum_column(Verdict))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    recording: Mapped[Recording] = relationship(back_populates="alerts")
    assigned_to: Mapped[User | None] = relationship()
    incident: Mapped["Incident | None"] = relationship(back_populates="alerts")
    actions: Mapped[list["IncidentAction"]] = relationship(
        back_populates="alert", order_by="IncidentAction.created_at, IncidentAction.id",
    )
    remarks: Mapped[list["OfficerRemark"]] = relationship(
        back_populates="alert", order_by="OfficerRemark.created_at, OfficerRemark.id",
    )
    findings: Mapped[list["OfficerFinding"]] = relationship(
        back_populates="alert", order_by="OfficerFinding.created_at, OfficerFinding.id",
    )
    assessments: Mapped[list["AlertAssessment"]] = relationship(
        order_by="AlertAssessment.created_at, AlertAssessment.id",
    )


class AlertRead(Base):
    """This user has seen this alert. It says nothing about the alert itself: whether somebody
    reviewed it is `Alert.status`, and only the officers' steps change that."""

    __tablename__ = "alert_reads"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    alert_id: Mapped[int] = mapped_column(
        ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True, index=True)
    read_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AlertAssessment(Base):
    """What one reading of the conversation said about an alert, written when that changed.

    The alert shows the current view. These rows show how it came about, also when a later reading
    no longer supports it. They never change or close the alert. What the reading said in words
    stays with the analysis, so the retention policy can still delete it.
    """

    __tablename__ = "alert_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    # "concern", "unclear", "harmless", or "not_mentioned"
    outcome: Mapped[str] = mapped_column(String(20))
    category: Mapped[str | None] = mapped_column(String(40))
    priority: Mapped[str | None] = mapped_column(String(20))
    lines: Mapped[list[int]] = mapped_column(JSON, default=list)
    signs: Mapped[list[str]] = mapped_column(JSON, default=list)
    # The conversation analysis this comes from. No foreign key: that one may be deleted.
    analysis_id: Mapped[int] = mapped_column()
    model_confidence: Mapped[float | None] = mapped_column(Float)
    engine: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    # How much of a running call had been heard. Null when a whole recording was read.
    heard_seconds: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AlertAssignment(Base):
    __tablename__ = "alert_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    officer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class OfficerRemark(Base):
    __tablename__ = "officer_remarks"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    alert: Mapped[Alert] = relationship(back_populates="remarks")
    author: Mapped[User] = relationship()


class OfficerFinding(Base):
    """What an officer concluded after reviewing the evidence. A new review adds a new row."""

    __tablename__ = "officer_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True)
    officer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    verdict: Mapped[Verdict] = mapped_column(enum_column(Verdict))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    alert: Mapped[Alert] = relationship(back_populates="findings")
    officer: Mapped[User] = relationship()


class ModelEvaluation(Base):
    """One measured run of an analysis setup on labelled fictional conversations."""

    __tablename__ = "model_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    dataset: Mapped[str] = mapped_column(String(40))
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    setup: Mapped[str] = mapped_column(String(80))
    engine: Mapped[str] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    metrics: Mapped[dict] = mapped_column(JSON)


class IncidentAction(Base):
    """Append-only history of what happened to an alert, and who did it."""

    __tablename__ = "incident_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # null means the system
    action: Mapped[ActionType] = mapped_column(enum_column(ActionType))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    alert: Mapped[Alert] = relationship(back_populates="actions")
    actor: Mapped[User | None] = relationship()


incident_officers = Table(
    "incident_officers", Base.metadata,
    Column("incident_id", ForeignKey("incidents.id"), primary_key=True),
    Column("officer_id", ForeignKey("users.id"), primary_key=True),
)


class Incident(Base):
    """A case that groups related alerts under responsible officers."""

    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[IncidentStatus] = mapped_column(
        enum_column(IncidentStatus), default=IncidentStatus.OPEN, index=True
    )
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    # Set while the incident waits for the superintendent to approve its closure.
    closure_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    created_by: Mapped[User] = relationship()
    officers: Mapped[list[User]] = relationship(
        secondary=incident_officers, order_by="User.full_name"
    )
    alerts: Mapped[list[Alert]] = relationship(
        back_populates="incident", order_by="Alert.created_at, Alert.id"
    )
    events: Mapped[list["IncidentEvent"]] = relationship(
        back_populates="incident", order_by="IncidentEvent.created_at, IncidentEvent.id"
    )


class IncidentEvent(Base):
    """Append-only history of an incident: remarks, linked alerts, officers and status."""

    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(ForeignKey("incidents.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    event: Mapped[IncidentEventType] = mapped_column(enum_column(IncidentEventType))
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id"))
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    incident: Mapped[Incident] = relationship(back_populates="events")
    actor: Mapped[User] = relationship()
    alert: Mapped[Alert | None] = relationship()


class AnalystFinding(Base):
    """What an analyst concluded from past conversations, sent to one person who can act on it.

    It never changes an alert or an incident.
    """

    __tablename__ = "analyst_findings"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(SealedText)
    # The conversations and alerts it rests on. All of them belong to facility_id.
    recording_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    alert_codes: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Null when the facility of the records is not known.
    facility_id: Mapped[int | None] = mapped_column(ForeignKey("facilities.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    answer: Mapped[str | None] = mapped_column(SealedText)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    answered_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    facility: Mapped[Facility | None] = relationship()
    author: Mapped[User] = relationship(foreign_keys=author_id)
    recipient: Mapped[User] = relationship(foreign_keys=recipient_id)
    answered_by: Mapped[User | None] = relationship(foreign_keys=answered_by_id)


class AuditLog(Base):
    """Security trail: sign-ins, access to sensitive records, every officer action."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    user: Mapped[User | None] = relationship()


# The database itself refuses to change or delete rows in these tables. See db.create_schema.
APPEND_ONLY_TABLES = (
    "audit_logs", "incident_actions", "incident_events", "officer_findings", "officer_remarks",
    "alert_assignments", "alert_assessments",
)


class AppSetting(Base):
    """Settings an administrator changes while the app runs."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    updated_by: Mapped[User | None] = relationship()


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(Text, default="")
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
