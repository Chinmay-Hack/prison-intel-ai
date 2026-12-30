"""Request and response shapes. The frontend mirrors these in src/lib/types.ts."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, StringConstraints, field_validator,
    model_validator,
)

from app.models import (
    ActionType, AlertStatus, AudioSource, Category, ChannelLayout, IncidentEventType,
    IncidentStatus, Priority, RecordingSource, RecordingStatus, SessionStatus, Side, Verdict,
)
from app.services.analysis.schema import Sign
from app.services.incidents import IncidentStep
from app.services.reviews import Step


# --- Auth ---------------------------------------------------------------------

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    role_label: str
    permissions: list[str]
    is_demo: bool
    photo_changed_at: datetime | None  # null without a photo
    # True after an administrator chose the password: nothing else works until it is changed.
    must_change_password: bool
    all_facilities: bool
    facilities: list[str]  # names, when not all of them


class ProfileOut(UserOut):
    designation: str
    email: str
    phone: str
    created_at: datetime
    last_login_at: datetime | None


class ProfileChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(max_length=120)
    designation: str = Field(max_length=120)
    email: str = Field(max_length=200)
    phone: str = Field(max_length=30)


class PasswordChange(BaseModel):
    """SecretStr shows as stars wherever the object might be printed or logged."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(min_length=1, max_length=200)
    new_password: SecretStr = Field(min_length=1, max_length=200)
    confirm_password: SecretStr = Field(min_length=1, max_length=200)


# --- Telephones ---------------------------------------------------------------

class TelephoneRef(BaseModel):
    """The station a call was made from. It names a place, never a person."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    prison: str
    block: str
    location: str


class TelephoneCounts(BaseModel):
    total: int
    active: int
    inactive: int
    # Audio feeds of active telephones. All of them are simulated in this prototype.
    connected: int
    disconnected: int
    calls: int


# --- Dashboard ----------------------------------------------------------------

class CountWithPrevious(BaseModel):
    value: int
    # Null when records do not reach back far enough for a fair comparison.
    previous: int | None


class CountWithOpen(BaseModel):
    value: int
    open: int


class PendingReviews(BaseModel):
    value: int
    by_priority: dict[Priority, int]


class HighPriority(CountWithPrevious):
    open: int


class ResolvedAlerts(CountWithPrevious):
    median_hours_to_resolve: float | None


class Kpis(BaseModel):
    recordings_analyzed: CountWithPrevious
    active_sessions: int
    flagged_conversations: int
    total_alerts: CountWithPrevious
    pending_reviews: PendingReviews
    acknowledged: int
    escalated: int
    critical: CountWithOpen
    emergency: CountWithOpen
    # Unresolved incidents across all dates; the dashboard filters do not apply.
    open_incidents: int
    high_priority: HighPriority
    resolved: ResolvedAlerts


class CategoryCount(BaseModel):
    category: Category
    total: int
    open: int


class TrendPoint(BaseModel):
    start: date
    end: date
    critical: int
    high: int
    medium: int
    low: int
    total: int


class LanguageCount(BaseModel):
    language: str
    count: int


class ProcessingStats(BaseModel):
    completed: int
    processing: int
    queued: int
    failed: int
    audio_hours: float
    median_processing_seconds: float | None
    # Seconds of audio transcribed per second of compute.
    speed_factor: float | None
    languages: list[LanguageCount]


class DashboardRange(BaseModel):
    start: date
    end: date
    previous_start: date
    previous_end: date


class DashboardOverview(BaseModel):
    range: DashboardRange
    kpis: Kpis
    categories: list[CategoryCount]
    # Now, for all telephones. The dashboard filters do not apply.
    telephones: TelephoneCounts
    trend_bucket: Literal["day", "week"]
    trend: list[TrendPoint]
    processing: ProcessingStats
    contains_demo_data: bool


class ActivityItem(BaseModel):
    """One officer action on an alert, an incident or a simulated live session."""

    id: int
    record: Literal["alert", "incident", "live"]
    code: str
    action: str
    actor: str
    # The alert's category, or the title of the incident or session. Withheld with the note where needed.
    category: Category | None = None
    title: str | None = None
    note: str | None
    created_at: datetime
    is_demo: bool


# --- Alerts -------------------------------------------------------------------

# Where a passage stands between the software and a person. "ai_observation" is a passage the AI
# listed without raising an alert. Null on alerts closed before findings were recorded.
ReviewStatus = Literal["ai_observation", "requires_review", "officer_verified", "not_substantiated"]


class AlertRow(BaseModel):
    code: str
    recording_code: str
    recording_title: str
    location: str
    # Null when the recording was not linked to a registered telephone.
    telephone: TelephoneRef | None
    session_code: str | None
    call_active: bool
    language: str | None
    category: Category
    priority: Priority
    status: AlertStatus
    evidence: str | None
    evidence_translation: str | None
    evidence_restricted: bool
    start_seconds: float
    end_seconds: float
    # Which end of the line said the evidence: "prison", "visitor", "speaker_1", "speaker_2" or
    # "unknown". Empty when nothing was recorded about it. Never an identity.
    speakers: list[str]
    assigned_to: str | None
    # The officer's own conclusion, once somebody has reviewed the evidence.
    verdict: Verdict | None
    review_status: ReviewStatus | None
    incident_code: str | None
    created_at: datetime
    is_demo: bool
    # Pending, and the person asking has not seen it. Only the alert list fills this in, and only
    # for people who get notifications.
    unread: bool = False


class Notice(BaseModel):
    """What a pop-up says about an alert. Never what was said in the call."""

    code: str
    category: Category
    priority: Priority
    telephone: TelephoneRef | None
    call_active: bool
    created_at: datetime


class NoticesOut(BaseModel):
    # Pending alerts, of any priority, that the person asking has not seen yet.
    unread: int
    # When the latest of those was raised. Marking all as read goes up to here and no further.
    newest: datetime | None
    # The high and critical ones of the last day, newest first.
    urgent: list[Notice]


class ReadRequest(BaseModel):
    """Either the alerts that were on the screen, or everything raised up to a moment."""

    codes: list[Annotated[str, Field(max_length=32)]] = Field(default=[], max_length=100)
    raised_until: AwareDatetime | None = None

    @model_validator(mode="after")
    def one_of_them(self):
        if bool(self.codes) == (self.raised_until is not None):
            raise ValueError("Name the alerts, or a moment, but not both.")
        return self


class AlertPage(BaseModel):
    items: list[AlertRow]
    total: int
    # For the current filters, before the status filter is applied.
    status_counts: dict[AlertStatus, int]
    page: int
    page_size: int


class AlertActionOut(BaseModel):
    id: int
    action: ActionType
    actor: str | None
    from_status: str | None
    to_status: str | None
    note: str | None
    created_at: datetime


class OfficerOut(BaseModel):
    id: int
    full_name: str
    role_label: str


class OfficerWorkload(OfficerOut):
    open_alerts: int
    pending_alerts: int
    # False for somebody who still holds alerts but no longer works as an officer.
    can_be_assigned: bool
    open_incidents: int


class RemarkOut(BaseModel):
    id: int
    author: str
    author_role: str
    body: str
    created_at: datetime


class OfficerFindingOut(BaseModel):
    id: int
    officer: str
    officer_role: str
    verdict: Verdict
    note: str
    created_at: datetime
    # False for conclusions replaced by a later review or set aside by reopening.
    is_current: bool


class Acknowledgement(BaseModel):
    by: str
    at: datetime


class IncidentRef(BaseModel):
    code: str
    title: str
    status: IncidentStatus


class Provenance(BaseModel):
    """Where an observation came from. The parts are separate on purpose: none is a probability."""

    engine: str
    is_ai: bool
    prompt_version: str | None
    analyzed_at: datetime | None
    # What the model says about itself. Never calibrated, so not a probability.
    model_confidence: float | None
    transcription_clarity: float | None
    context_completeness: Literal["whole", "so_far", "stopped_early"] | None
    # Every line shown as evidence was found in the stored transcript.
    evidence_line_count: int
    context_lines: list[int]
    session_code: str | None


class AssessmentOut(BaseModel):
    """What one reading of the conversation said about this alert."""

    outcome: Literal["concern", "unclear", "harmless", "not_mentioned"]
    category: Category | None
    priority: Priority | None
    lines: list[int]
    signs: list[Sign]
    # Null when the analysis was deleted, or for roles that may not read conversations.
    explanation: str | None
    engine: str
    prompt_version: str | None
    heard_seconds: float | None
    created_at: datetime


class EchoOut(BaseModel):
    """A passage of an earlier call that uses the same expressions."""

    recording_code: str
    recorded_at: datetime
    words: list[str]
    lines: list["TranscriptLine"]
    alert_codes: list[str]


class EarlierCallsOut(BaseModel):
    telephone: TelephoneRef | None
    calls_compared: int
    echoes: list[EchoOut]


class AlertDetail(AlertRow):
    signs: list[Sign]
    # Oldest first, one entry for each time the assessment changed.
    assessments: list[AssessmentOut]
    # Written by the analysis engine. Officer conclusions are in officer_findings.
    reasoning: str | None
    uncertainties: list[str]
    recommended_review: str | None
    analysis_engine: str
    provenance: Provenance
    requires_human_review: bool
    actions: list[AlertActionOut]
    assigned_officer: OfficerOut | None
    acknowledged: Acknowledgement | None
    officer_findings: list[OfficerFindingOut]
    remarks: list[RemarkOut]
    incident: IncidentRef | None
    allowed_steps: list[Step]


Explanation = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=5, max_length=2000)
]
AlertCodes = Annotated[list[str], Field(min_length=1, max_length=50)]


class AssignRequest(BaseModel):
    officer_id: int


class RemarkRequest(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=2000)]


class ReasonRequest(BaseModel):
    reason: Explanation


class FindingRequest(BaseModel):
    verdict: Verdict
    note: Explanation


class ResolveRequest(BaseModel):
    note: Explanation


# --- Incidents ----------------------------------------------------------------

class IncidentRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    alert_codes: AlertCodes


class LinkRequest(BaseModel):
    alert_codes: AlertCodes


class OfficersRequest(BaseModel):
    officer_ids: Annotated[list[int], Field(min_length=1, max_length=20)]


class IncidentRow(BaseModel):
    code: str
    title: str
    status: IncidentStatus
    # The most urgent priority among the linked alerts.
    priority: Priority
    alert_count: int
    open_alerts: int
    officers: list[OfficerOut]
    created_by: str
    created_at: datetime
    updated_at: datetime
    # Set while it waits for the superintendent to approve the closure.
    closure_requested_at: datetime | None
    is_demo: bool


class IncidentPage(BaseModel):
    items: list[IncidentRow]
    total: int
    status_counts: dict[IncidentStatus, int]
    page: int
    page_size: int


class IncidentEventOut(BaseModel):
    id: int
    event: IncidentEventType
    actor: str
    actor_role: str
    alert_code: str | None
    from_status: str | None
    to_status: str | None
    note: str | None
    created_at: datetime


class IncidentDetail(IncidentRow):
    description: str
    resolved_at: datetime | None
    alerts: list[AlertRow]
    events: list[IncidentEventOut]
    allowed_steps: list[IncidentStep]


# --- Audit trail --------------------------------------------------------------

class AuditEntry(BaseModel):
    id: int
    created_at: datetime
    user: str | None
    username: str | None
    action: str
    entity_type: str | None
    entity_id: str | None
    detail: dict
    success: bool
    ip_address: str | None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    page: int
    page_size: int


# --- Recordings and transcripts -----------------------------------------------

class UploadRules(BaseModel):
    extensions: list[str]
    max_mb: int
    max_minutes: int
    languages: dict[str, str]


class RecordingAlert(BaseModel):
    code: str
    category: Category
    priority: Priority
    status: AlertStatus


class RecordingRow(BaseModel):
    code: str
    title: str
    source: RecordingSource
    status: RecordingStatus
    stage: Literal["transcribing", "analyzing"] | None
    progress: float | None
    error_message: str | None
    location: str
    telephone: TelephoneRef | None
    session_code: str | None
    language: str | None
    duration_seconds: float
    size_bytes: int | None
    uploaded_by: str | None
    recorded_at: datetime
    created_at: datetime
    has_audio: bool
    is_demo: bool
    alerts: list[RecordingAlert]


class RecordingPage(BaseModel):
    items: list[RecordingRow]
    total: int
    page: int
    page_size: int
    # Recordings anywhere in the list, not only on this page, that are still being worked on.
    in_progress: int


class TranscriptLine(BaseModel):
    position: int
    start_seconds: float
    end_seconds: float
    # "prison", "visitor", "speaker_1", "speaker_2", "unknown", or a label on hand-written records.
    speaker: str | None
    language: str | None
    # Judged by the letters, most used first: Kannada with English words gives both.
    written_in: list[str]
    text: str
    translation: str | None


class ChannelOut(BaseModel):
    side: Side
    attribution: Literal["source_channel", "voice_separation", "none"]
    note: str | None
    waveform: list[float] | None


class FindingOut(BaseModel):
    category: Category
    priority: Priority
    status: AlertStatus
    alert_code: str
    lines: list[int]
    reasoning: str
    uncertainties: list[str]
    recommended_review: str | None
    speakers: list[str] = []
    signs: list[Sign] = []


class ConsideredOut(BaseModel):
    lines: list[int]
    reason: str


class UnclearOut(ConsideredOut):
    """A possible concern without enough evidence to judge it, so it raised no alert."""

    category: Category
    signs: list[Sign] = []


class AnalysisOut(BaseModel):
    engine: str
    failed: bool
    prompt_version: str | None
    note: str | None
    seconds: float
    created_at: datetime
    considered: list[ConsideredOut]
    unclear: list[UnclearOut]


class RecordingDetail(RecordingRow):
    summary: str | None
    notice: str | None
    speech_model: str | None
    processing_seconds: float | None
    original_filename: str | None
    authorization_reference: str | None
    waveform: list[float] | None
    channels: list[ChannelOut]
    languages: list[str]
    lines: list[TranscriptLine]
    findings: list[FindingOut]
    # Null on demo records that were written by hand and never analyzed.
    analysis: AnalysisOut | None


# --- AI Intelligence ----------------------------------------------------------

class EngineInfo(BaseModel):
    # Only the state "working" means that the model has really answered.
    provider: Literal["ollama", "claude", "rules"]
    is_local: bool
    state: Literal["not_configured", "unchecked", "working", "failing"]
    # The rest is filled in for administrators only.
    model: str | None = None
    prompt_version: str | None = None
    # Size of the loaded local model, and the share of it on the GPU. Null when not loaded.
    memory_gb: float | None = None
    on_gpu: float | None = None
    detail: str = ""
    checked_at: datetime | None = None


class EvaluationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    created_at: datetime
    dataset: str
    engine: str
    prompt_version: str | None
    setup: str
    metrics: dict


class AnalysisCounts(BaseModel):
    analyzed: int
    # The newest run did not succeed, so nothing is known about these conversations.
    failed: int
    flagged: int
    clear: int
    # Clear conversations that contained strong wording the engine explained away.
    clear_with_strong_wording: int


class QuotedLines(BaseModel):
    text: str
    translation: str | None
    start_seconds: float


class AnalyzedFinding(BaseModel):
    alert_code: str
    category: Category
    priority: Priority
    quote: QuotedLines
    reasoning: str


class AnalyzedConsidered(BaseModel):
    quote: QuotedLines
    reason: str


class AnalyzedUnclear(AnalyzedConsidered):
    category: Category


class AnalyzedConversation(BaseModel):
    recording_code: str
    title: str
    language: str | None
    duration_seconds: float
    is_demo: bool
    engine: str
    note: str | None
    summary: str | None
    analyzed_at: datetime
    findings: list[AnalyzedFinding]
    considered: list[AnalyzedConsidered]
    unclear: list[AnalyzedUnclear]


# --- Simulated live monitoring ------------------------------------------------

class ScenarioOut(BaseModel):
    key: str
    title: str
    shows: str
    language: str
    languages: list[str]
    two_channels: bool
    duration_seconds: float


class LiveRecording(BaseModel):
    code: str
    channel_layout: ChannelLayout | None
    title: str
    language: str | None
    duration_seconds: float
    is_demo: bool


class LiveSources(BaseModel):
    """Prerecorded audio that a session can play. Nothing else can be a source."""

    scenarios: list[ScenarioOut]
    recordings: list[LiveRecording]
    max_minutes: int
    max_sessions: int


class LiveRequest(BaseModel):
    telephone_code: str = Field(min_length=1, max_length=32)
    scenario: str | None = None
    # The whole call, or only its prison side when `visitor_recording_code` holds the other one.
    recording_code: str | None = None
    visitor_recording_code: str | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if bool(self.scenario) == bool(self.recording_code):
            raise ValueError("Choose one scenario or one recording.")
        if self.visitor_recording_code and not self.recording_code:
            raise ValueError("Choose the prison side as well.")
        return self


# "waiting": a call between two phones that have not both joined yet.
# "finishing": all audio was heard, and the last of it is still being worked on.
# "disconnected": the audio feed is gone and the session waits for it.
LiveState = Literal["waiting", "running", "paused", "disconnected", "finishing", "ended", "failed"]


# The first two are about prerecorded audio, the others about calls between two phones.
EndReason = Literal["finished", "stopped", "officer_ended", "hung_up", "lost", "time_limit",
                    "not_joined", "cancelled", "failed"]
LiveKind = Literal["prerecorded", "two_phones"]


class PhoneOut(BaseModel):
    """One end of a call between two phones, as it is now or was at the end."""

    side: Side
    state: Literal["waiting", "expired", "joining", "connected", "reconnecting", "left", "not_joined"]
    # What the phone says about its direct line to the other phone.
    link: Literal["new", "connecting", "connected", "failed"]
    joined_at: datetime | None
    speaking: bool
    levels: list[float]  # loudness of the newest seconds, 0 to 1, four for each second
    interruptions: int
    missing_seconds: float  # sound that never arrived here


class JoiningPlace(BaseModel):
    state: str
    # How long a phone can still join. Null while the place is taken.
    seconds_left: int | None
    # The QR code of this side, once for each of `pages`: rows of "0" and "1", 1 is dark. It holds
    # a random token for this call and this side. Whoever scans it can join. Empty once taken.
    qr: list[list[str]]


class JoiningOut(BaseModel):
    """What the officer needs to let the two phones join."""

    pages: list[str]  # one for each network of this computer, the most likely one first
    visitor: JoiningPlace
    prison: JoiningPlace
    prison_link: str | None  # opens the prisoner side on this computer


class PhoneCallRequest(BaseModel):
    telephone_code: str = Field(min_length=1, max_length=32)


class LiveWork(BaseModel):
    """What the graphics card still owes this call. Waiting is shown, never hidden."""

    transcribing: bool
    analyzing: bool
    # Place in the queue, 1 is next. Null when the call is not waiting.
    speech_queue: int | None
    analysis_queue: int | None
    # Audio already heard but not transcribed, and transcript lines not analyzed.
    behind_seconds: float
    unread_lines: int
    is_urgent: bool
    # Seconds from hearing the newest audio to having its text, and what the last reading took.
    # Waiting for other calls is included. Null before the first one.
    speech_delay: float | None
    analysis_seconds: float | None


class LiveRow(BaseModel):
    code: str
    name: str
    kind: LiveKind
    state: LiveState
    phones: list[PhoneOut]  # empty for prerecorded audio
    telephone: TelephoneRef | None
    language: str | None
    # Null once the call is over.
    work: LiveWork | None
    # Null on older demo sessions, which stored no conversation.
    recording_code: str | None
    started_by: str | None
    started_at: datetime
    ended_at: datetime | None
    end_reason: EndReason | None
    error_message: str | None
    duration_seconds: float | None
    heard_seconds: float | None
    alert_count: int
    can_control: bool
    is_demo: bool


class LiveList(BaseModel):
    active: list[LiveRow]
    recent: list[LiveRow]


class LiveAlert(FindingOut):
    evidence: str
    evidence_translation: str | None
    start_seconds: float
    end_seconds: float
    analysis_engine: str


class Reading(BaseModel):
    """One analysis of the conversation as far as it had been heard."""

    heard_seconds: float
    engine: str
    failed: bool
    note: str | None
    summary: str | None
    seconds: float
    alert_codes: list[str]
    considered: list[ConsideredOut]
    unclear: list[UnclearOut]


class DraftOut(BaseModel):
    side: Side
    text: str


class LiveUpdate(LiveRow):
    notice: str | None
    chunks_processed: int
    transcribing: bool
    analyzing: bool
    # The line being spoken now. It may still change, so it is not stored or analyzed yet.
    draft: str | None
    drafts: list[DraftOut]
    languages: list[str]
    # Transcript lines from this number on. The viewer already has the earlier ones.
    lines_from: int
    lines: list[TranscriptLine]
    alerts: list[LiveAlert]
    readings: list[Reading]


class LiveDetail(LiveUpdate):
    waveform: list[float] | None
    channels: list[ChannelOut]


class QueueLoad(BaseModel):
    waiting: int
    busy: bool
    longest_wait_seconds: float


class CallLoad(BaseModel):
    code: str
    telephone_code: str | None
    behind_seconds: float
    speech_delay: float | None
    analysis_seconds: float | None
    is_urgent: bool


class LoadOut(BaseModel):
    """What the shared models are doing. Calls take turns, they are never served all at once."""

    speech: QueueLoad
    analysis: QueueLoad
    recordings_waiting: int
    calls: list[CallLoad]
    max_sessions: int
    # Averages over the last ten minutes. Null when nothing was done.
    speech_delay_average: float | None
    analysis_seconds_average: float | None


class ComputerLoad(BaseModel):
    """Null when a figure cannot be read."""

    gpu_name: str | None
    gpu_memory_used_mb: int | None
    gpu_memory_total_mb: int | None
    gpu_percent: int | None
    memory_used_gb: float | None
    memory_total_gb: float | None


class IntelligencePage(BaseModel):
    engine: EngineInfo
    counts: AnalysisCounts
    items: list[AnalyzedConversation]
    total: int
    page: int
    page_size: int


# --- Telephone register -------------------------------------------------------

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StationId = Annotated[str, StringConstraints(
    strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{1,31}$"
)]


class FacilityRequest(BaseModel):
    name: Short
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    is_demo: bool


class FacilityChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Short | None = None
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None = None


class FacilityOut(BaseModel):
    code: str
    name: str
    place: str
    is_demo: bool
    telephones: int
    active_calls: int


class TelephoneRequest(BaseModel):
    # Left out: the system gives the next free number.
    code: StationId | None = None
    name: Short
    prison: Short
    block: Annotated[Short, Field(max_length=80)]
    station_number: Annotated[Short, Field(max_length=20)]
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    is_active: bool = True
    feed_connected: bool = False
    audio_source: AudioSource = AudioSource.SIMULATED
    channel_layout: ChannelLayout = ChannelLayout.PRISON_FIRST
    monitoring_authorized: bool = False
    authorization_reference: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=120)
    ] = ""
    is_demo: bool

    @model_validator(mode="after")
    def approval_needs_a_reference(self):
        if self.monitoring_authorized and len(self.authorization_reference) < 3:
            raise ValueError("Authorized monitoring needs an authorization reference.")
        return self


class BulkRequest(BaseModel):
    telephones: Annotated[list[TelephoneRequest], Field(min_length=1, max_length=200)]


class TelephoneChange(BaseModel):
    """Only the given fields change. The station ID never does, so history stays with it."""

    model_config = ConfigDict(extra="forbid")

    name: Short | None = None
    prison: Short | None = None
    block: Annotated[Short, Field(max_length=80)] | None = None
    station_number: Annotated[Short, Field(max_length=20)] | None = None
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] | None = None
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
    audio_source: AudioSource | None = None
    channel_layout: ChannelLayout | None = None
    monitoring_authorized: bool | None = None
    authorization_reference: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None

    @field_validator("*", mode="before")
    @classmethod
    def no_empty_values(cls, value):
        if value is None:
            raise ValueError("Leave a field out to keep it.")
        return value


class FeedRequest(BaseModel):
    connected: bool


class TelephoneCall(BaseModel):
    """The call in progress. Its title is withheld from roles that may not read conversations."""

    code: str
    name: str | None
    kind: LiveKind
    state: LiveState
    phones: list[PhoneOut]
    started_at: datetime
    heard_seconds: float | None
    duration_seconds: float | None
    language: str | None
    alert_count: int
    can_control: bool
    work: LiveWork | None


class TelephoneOut(TelephoneRef):
    station_number: str
    # Only for administrators and for the officers who start calls.
    access_number: str | None
    description: str
    is_active: bool
    feed_connected: bool
    feed_changed_at: datetime | None
    audio_source: AudioSource
    # Null: nobody has said yet how this station's audio keeps the two sides.
    channel_layout: ChannelLayout | None
    monitoring_authorized: bool
    authorization_reference: str
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    status: Literal["inactive", "in_call", "idle", "disconnected"]
    call_count: int
    alert_count: int
    pending_alerts: int
    last_activity_at: datetime | None
    call: TelephoneCall | None


class Area(BaseModel):
    prison: str
    block: str


class TelephoneList(BaseModel):
    items: list[TelephoneOut]
    counts: TelephoneCounts
    areas: list[Area]


class CallRow(BaseModel):
    recording_code: str
    session_code: str | None
    title: str
    source: RecordingSource
    status: RecordingStatus
    language: str | None
    duration_seconds: float
    recorded_at: datetime
    alert_count: int
    is_demo: bool


class TelephoneDetail(TelephoneOut):
    calls: list[CallRow]


# --- Reports ------------------------------------------------------------------

class PlaceReport(BaseModel):
    # Null in the report by block, and for conversations without a registered telephone.
    telephone_code: str | None
    name: str
    prison: str
    block: str
    conversations: int
    live_calls: int
    minutes: float
    failed: int
    flagged: int
    alerts: int
    urgent: int
    pending: int


class CategoryReport(BaseModel):
    category: Category
    total: int
    by_priority: dict[Priority, int]
    by_status: dict[AlertStatus, int]
    # What officers concluded. Alerts without a finding are in neither.
    confirmed: int
    not_confirmed: int


class PendingReport(BaseModel):
    alert_code: str
    category: Category
    priority: Priority
    telephone_code: str | None
    block: str | None
    assigned_to: str | None
    created_at: datetime


class IncidentReport(BaseModel):
    code: str
    title: str | None
    status: IncidentStatus
    alert_codes: list[str]
    telephone_codes: list[str]
    officers: list[str]
    events: int
    created_at: datetime
    resolved_at: datetime | None
    is_demo: bool


class OfficerReport(BaseModel):
    officer: str
    role: str
    acknowledged: int
    assigned: int
    findings: int
    remarks: int
    escalated: int
    resolved: int
    reopened: int
    incidents_opened: int
    sessions_started: int


class MonitoringReport(BaseModel):
    session_code: str
    telephone_code: str | None
    block: str | None
    started_by: str | None
    started_at: datetime
    ended_at: datetime | None
    status: SessionStatus
    end_reason: str | None
    heard_seconds: float | None
    alerts: int
    is_demo: bool


class Report(BaseModel):
    start: date
    end: date
    telephones: list[PlaceReport]
    blocks: list[PlaceReport]
    categories: list[CategoryReport]
    pending: list[PendingReport]
    incidents: list[IncidentReport]
    # What each officer did. Null for roles that may not see it.
    officers: list[OfficerReport] | None
    monitoring: list[MonitoringReport]


# --- Settings -----------------------------------------------------------------

class RetentionRequest(BaseModel):
    enabled: bool
    days: int = Field(ge=30, le=3650)


class RetentionOut(RetentionRequest):
    # Conversations this rule would delete now.
    due_now: int
    changed_by: str | None
    changed_at: datetime | None


class SecurityRequest(BaseModel):
    """Sign-in limits. The bounds are in services/security_policy.py."""

    model_config = ConfigDict(extra="forbid")

    session_hours: int = Field(ge=1, le=24)
    session_idle_minutes: int = Field(ge=5, le=480)
    max_failed_logins: int = Field(ge=3, le=10)
    lockout_minutes: int = Field(ge=1, le=120)


class CategoriesRequest(BaseModel):
    """The lowest priority an alert of each category gets."""

    model_config = ConfigDict(extra="forbid")

    lowest: dict[Category, Priority]


class SettingsOut(BaseModel):
    retention: RetentionOut
    security: SecurityRequest
    categories: dict[Category, Priority]
    speech_model: str
    analysis_model: str | None
    analysis_is_local: bool
    max_live_sessions: int
    max_live_minutes: int
    max_upload_mb: int
    max_audio_minutes: int
    encryption: str


# --- System -------------------------------------------------------------------

class HealthComponent(BaseModel):
    key: str
    label: str
    status: Literal["operational", "degraded", "down", "not_configured"]
    detail: str
    latency_ms: float | None = None


class SystemHealth(BaseModel):
    status: Literal["operational", "degraded", "down"]
    checked_at: datetime
    components: list[HealthComponent]


# --- Accounts -----------------------------------------------------------------

Username = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$")]


class RoleOut(BaseModel):
    name: str
    label: str
    description: str
    permissions: list[str]


class AccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    role: str = Field(max_length=32)
    all_facilities: bool
    facility_codes: list[str] = Field(default=[], max_length=200)


class AccountPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(min_length=1, max_length=200)
    confirm_password: SecretStr = Field(min_length=1, max_length=200)


class NewAccount(AccountRequest, AccountPassword):
    username: Username


class AccountOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    role_label: str
    designation: str
    is_active: bool
    is_locked: bool
    must_change_password: bool
    all_facilities: bool
    facility_codes: list[str]
    open_alerts: int
    created_at: datetime
    last_login_at: datetime | None
    is_demo: bool


# --- Role dashboards ----------------------------------------------------------

class RoleCount(BaseModel):
    role: str
    label: str
    active: int
    inactive: int


class SecurityEvents(BaseModel):
    """The last seven days."""

    failed_sign_ins: int
    refused: int
    account_changes: int
    password_changes: int
    settings_changes: int


class AdminDashboard(BaseModel):
    roles: list[RoleCount]
    locked_accounts: int
    must_change_password: int
    signed_in: int
    facilities: int
    telephones: TelephoneCounts
    retention_enabled: bool
    retention_days: int
    security: SecurityEvents


class FacilityOverview(BaseModel):
    code: str | None  # null for records without a known facility
    name: str
    telephones: int
    active_calls: int
    open_alerts: int
    urgent_alerts: int
    unassigned_alerts: int
    escalated_alerts: int


class SuperintendentDashboard(BaseModel):
    facilities: list[FacilityOverview]
    active_calls: int
    open_alerts: int
    open_critical: int
    escalated: int
    unassigned: int
    oldest_open_alert: datetime | None
    open_incidents: int
    awaiting_approval: int
    open_findings: int


class OfficerDashboard(BaseModel):
    to_acknowledge: int
    in_review: int
    escalated: int
    unassigned: int
    open_incidents: int
    awaiting_approval: int
    open_findings: int
    active_calls: int
    calls_today: int
    reviewed_today: int


class AnalystDashboard(BaseModel):
    conversations: int
    with_audio: int
    flagged: int
    audio_hours: float
    first: datetime | None
    last: datetime | None
    findings: int
    findings_waiting: int


# --- Analysis -----------------------------------------------------------------

class RecurringPattern(BaseModel):
    """The same category in several conversations of one telephone. It is not about a person."""

    telephone_code: str
    telephone_name: str
    prison: str
    category: Category
    conversations: int
    weeks: int
    first: datetime
    last: datetime
    confirmed: int
    not_confirmed: int


class Patterns(BaseModel):
    alerts: int
    recurring: list[RecurringPattern]
    # Alerts by local weekday (Monday first) and hour of the call.
    by_hour: list[list[int]]


class ComparedIncident(BaseModel):
    code: str
    title: str
    status: IncidentStatus
    created_at: datetime
    resolved_at: datetime | None
    alerts: int
    telephone_codes: list[str]
    categories: list[Category]
    languages: list[str]
    confirmed: int


class IncidentComparison(BaseModel):
    items: list[ComparedIncident]
    shared_telephones: list[str]
    shared_categories: list[Category]


class AnalystFindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=6000)]
    recipient_id: int
    recording_codes: list[str] = Field(default=[], max_length=50)
    alert_codes: list[str] = Field(default=[], max_length=50)


class AnalystFindingRow(BaseModel):
    code: str
    title: str
    author: str
    recipient: str
    facility: str | None
    records: int
    created_at: datetime
    answered_at: datetime | None


class AnalystFindingPage(BaseModel):
    items: list[AnalystFindingRow]
    total: int
    page: int
    page_size: int


class AnalystFindingDetail(AnalystFindingRow):
    body: str
    recording_codes: list[str]
    alert_codes: list[str]
    answer: str | None
    answered_by: str | None
    can_answer: bool
