/** API shapes. Keep in step with backend/app/schemas.py. */

export const CATEGORIES = [
  'threatening_statement',
  'abusive_language',
  'intimidation_coercion',
  'planned_violence',
  'escape_discussion',
  'prohibited_activity',
  'emergency_distress',
] as const
export type Category = (typeof CATEGORIES)[number]

/** Most urgent first. */
export const PRIORITIES = ['critical', 'high', 'medium', 'low'] as const
export type Priority = (typeof PRIORITIES)[number]

export const ALERT_STATUSES = ['pending', 'acknowledged', 'escalated', 'resolved'] as const
export type AlertStatus = (typeof ALERT_STATUSES)[number]

export type ActionType =
  | 'created'
  | 'acknowledged'
  | 'assigned'
  | 'remark_added'
  | 'escalated'
  | 'reviewed'
  | 'resolved'
  | 'reopened'
  | 'linked'
  | 'unlinked'
  | 'updated'

/** An officer's conclusion about the passage. Never about anyone's guilt. */
export const VERDICTS = ['confirmed', 'not_confirmed', 'unclear'] as const
export type Verdict = (typeof VERDICTS)[number]

export type AlertStep =
  | 'acknowledge'
  | 'assign'
  | 'remark'
  | 'review'
  | 'escalate'
  | 'resolve'
  | 'reopen'

export const INCIDENT_STATUSES = ['open', 'in_progress', 'resolved'] as const
export type IncidentStatus = (typeof INCIDENT_STATUSES)[number]

export type IncidentEventType =
  | 'created'
  | 'alert_linked'
  | 'alert_unlinked'
  | 'officers_changed'
  | 'remark_added'
  | 'started'
  | 'closure_requested'
  | 'returned'
  | 'resolved'
  | 'reopened'

export type IncidentStep =
  | 'link'
  | 'unlink'
  | 'assign'
  | 'remark'
  | 'start'
  | 'request_closure'
  | 'return'
  | 'resolve'
  | 'reopen'

export type Permission =
  | 'dashboard.view'
  | 'transcripts.view'
  | 'live.view'
  | 'monitoring.manage'
  | 'recordings.upload'
  | 'intelligence.view'
  | 'alerts.view'
  | 'alerts.review'
  | 'alerts.respond'
  | 'alerts.assign'
  | 'analysis.run'
  | 'findings.submit'
  | 'findings.receive'
  | 'reports.view'
  | 'performance.view'
  | 'telephones.manage'
  | 'audit.view'
  | 'users.manage'
  | 'settings.manage'

export interface User {
  id: number
  username: string
  full_name: string
  role: string
  role_label: string
  permissions: Permission[]
  is_demo: boolean
  /** Null without a photo. */
  photo_changed_at: string | null
  /** An administrator chose the password: nothing else works until it is changed. */
  must_change_password: boolean
  all_facilities: boolean
  /** Names, when not all of them. */
  facilities: string[]
}

/** What officers can change about themselves. */
export interface ProfileDetails {
  full_name: string
  designation: string
  email: string
  phone: string
}

export interface Profile extends User, ProfileDetails {
  created_at: string
  last_login_at: string | null
}

/** The station a call was made from. It names a place, never a person. */
export interface TelephoneRef {
  code: string
  name: string
  prison: string
  block: string
  location: string
}

export interface TelephoneCounts {
  total: number
  active: number
  inactive: number
  connected: number
  disconnected: number
  calls: number
}

export interface CountWithPrevious {
  value: number
  /** Null when records do not reach back far enough for a fair comparison. */
  previous: number | null
}

export interface TrendPoint extends Record<Priority, number> {
  start: string
  end: string
  total: number
}

export interface CategoryCount {
  category: Category
  total: number
  open: number
}

export interface ProcessingStats {
  completed: number
  processing: number
  queued: number
  failed: number
  audio_hours: number
  median_processing_seconds: number | null
  speed_factor: number | null
  languages: { language: string; count: number }[]
}

export interface Kpis {
  recordings_analyzed: CountWithPrevious
  active_sessions: number
  flagged_conversations: number
  total_alerts: CountWithPrevious
  pending_reviews: { value: number; by_priority: Record<Priority, number> }
  acknowledged: number
  escalated: number
  /** Across all dates; the dashboard filters do not apply. */
  open_incidents: number
  high_priority: CountWithPrevious & { open: number }
  critical: { value: number; open: number }
  emergency: { value: number; open: number }
  resolved: CountWithPrevious & { median_hours_to_resolve: number | null }
}

export interface DashboardOverview {
  range: { start: string; end: string; previous_start: string; previous_end: string }
  kpis: Kpis
  categories: CategoryCount[]
  /** Now, for all telephones. The dashboard filters do not apply. */
  telephones: TelephoneCounts
  trend_bucket: 'day' | 'week'
  trend: TrendPoint[]
  processing: ProcessingStats
  contains_demo_data: boolean
}

interface ActivityBase {
  id: number
  code: string
  actor: string
  note: string | null
  created_at: string
  is_demo: boolean
}
export type ActivityItem = ActivityBase &
  (
    | { record: 'alert'; action: ActionType; category: Category }
    | { record: 'incident'; action: IncidentEventType; title: string | null }
    | { record: 'live'; action: 'started'; title: string | null }
  )

/** Where a passage stands between the software and a person. */
export type ReviewStatus =
  | 'ai_observation'
  | 'requires_review'
  | 'officer_verified'
  | 'not_substantiated'

/** What in a conversation points to a hidden meaning. A reason to look closer, never proof. */
export type Sign =
  | 'indirect_reference'
  | 'unusual_arrangement'
  | 'repeated_reference'
  | 'contradiction'
  | 'coordination'
  | 'veiled_pressure'

/** What one reading of the conversation said about an alert. Stored when that changed. */
export interface Assessment {
  outcome: 'concern' | 'unclear' | 'harmless' | 'not_mentioned'
  category: Category | null
  priority: Priority | null
  lines: number[]
  signs: Sign[]
  explanation: string | null
  engine: string
  prompt_version: string | null
  /** How much of a running call had been heard. Null when a whole recording was read. */
  heard_seconds: number | null
  created_at: string
}

export interface EarlierCalls {
  telephone: TelephoneRef | null
  calls_compared: number
  echoes: {
    recording_code: string
    recorded_at: string
    words: string[]
    lines: TranscriptLine[]
    alert_codes: string[]
  }[]
}

export interface AlertRow {
  code: string
  recording_code: string
  recording_title: string
  location: string
  telephone: TelephoneRef | null
  session_code: string | null
  call_active: boolean
  language: string | null
  category: Category
  priority: Priority
  status: AlertStatus
  evidence: string | null
  evidence_translation: string | null
  evidence_restricted: boolean
  start_seconds: number
  end_seconds: number
  speakers: string[]
  assigned_to: string | null
  /** Null until an officer has reviewed the evidence. */
  verdict: Verdict | null
  /** Null on alerts closed before findings were recorded separately. */
  review_status: ReviewStatus | null
  incident_code: string | null
  created_at: string
  is_demo: boolean
  /** Pending, and not seen by this user. Only filled in on the alert list. */
  unread: boolean
}

/** What a pop-up says about an alert. */
export type Notice = Pick<
  AlertRow,
  'code' | 'category' | 'priority' | 'telephone' | 'call_active' | 'created_at'
>

export interface Notices {
  /** Pending alerts that this user has not seen yet. Seeing one does not review it. */
  unread: number
  /** When the latest of those was raised. */
  newest: string | null
  /** High and critical ones of the last day, newest first. */
  urgent: Notice[]
}

export interface AlertPage {
  items: AlertRow[]
  total: number
  /** For the current filters, before the status filter is applied. */
  status_counts: Record<AlertStatus, number>
  page: number
  page_size: number
}

export interface Officer {
  id: number
  full_name: string
  role_label: string
}

export interface OfficerWorkload extends Officer {
  open_alerts: number
  pending_alerts: number
  /** False for somebody who still holds alerts but no longer works as an officer. */
  can_be_assigned: boolean
  open_incidents: number
}

export interface OfficerFinding {
  id: number
  officer: string
  officer_role: string
  verdict: Verdict
  note: string
  created_at: string
  /** False once a later review or a reopening has set it aside. */
  is_current: boolean
}

export interface Remark {
  id: number
  author: string
  author_role: string
  body: string
  created_at: string
}

export interface Provenance {
  engine: string
  is_ai: boolean
  prompt_version: string | null
  analyzed_at: string | null
  /** What the model says about itself. Never calibrated, so not a probability. */
  model_confidence: number | null
  transcription_clarity: number | null
  context_completeness: 'whole' | 'so_far' | 'stopped_early' | null
  evidence_line_count: number
  context_lines: number[]
  session_code: string | null
}

export interface AlertDetail extends AlertRow {
  signs: Sign[]
  /** Oldest first. Empty on alerts raised before this was recorded. */
  assessments: Assessment[]
  assigned_officer: Officer | null
  acknowledged: { by: string; at: string } | null
  officer_findings: OfficerFinding[]
  remarks: Remark[]
  incident: { code: string; title: string; status: IncidentStatus } | null
  /** What the signed-in user may do now. The server decides again on every request. */
  allowed_steps: AlertStep[]
  /** Written by the analysis engine, unlike officer_findings. */
  reasoning: string | null
  uncertainties: string[]
  recommended_review: string | null
  analysis_engine: string
  provenance: Provenance
  requires_human_review: boolean
  actions: {
    id: number
    action: ActionType
    actor: string | null
    from_status: string | null
    to_status: string | null
    note: string | null
    created_at: string
  }[]
}

export interface IncidentRow {
  code: string
  title: string
  status: IncidentStatus
  /** The most urgent priority among the linked alerts. */
  priority: Priority
  alert_count: number
  open_alerts: number
  officers: Officer[]
  created_by: string
  created_at: string
  updated_at: string
  /** Set while it waits for the superintendent to approve the closure. */
  closure_requested_at: string | null
  is_demo: boolean
}

export interface IncidentPage {
  items: IncidentRow[]
  total: number
  status_counts: Record<IncidentStatus, number>
  page: number
  page_size: number
}

export interface IncidentDetail extends IncidentRow {
  description: string
  resolved_at: string | null
  alerts: AlertRow[]
  events: {
    id: number
    event: IncidentEventType
    actor: string
    actor_role: string
    alert_code: string | null
    from_status: string | null
    to_status: string | null
    note: string | null
    created_at: string
  }[]
  allowed_steps: IncidentStep[]
}

export interface AuditEntry {
  id: number
  created_at: string
  user: string | null
  username: string | null
  action: string
  entity_type: string | null
  entity_id: string | null
  detail: Record<string, unknown>
  success: boolean
  ip_address: string | null
}

export interface AuditPage {
  items: AuditEntry[]
  total: number
  page: number
  page_size: number
}

export type RecordingStatus = 'queued' | 'processing' | 'completed' | 'failed'
export type LanguageCode = 'kn' | 'en' | 'hi'

export interface UploadRules {
  extensions: string[]
  max_mb: number
  max_minutes: number
  languages: Record<LanguageCode, string>
}

export interface RecordingAlert {
  code: string
  category: Category
  priority: Priority
  status: AlertStatus
}

export interface RecordingRow {
  code: string
  title: string
  source: 'upload' | 'simulated_live' | 'authorized_live'
  status: RecordingStatus
  stage: 'transcribing' | 'analyzing' | null
  progress: number | null
  error_message: string | null
  location: string
  telephone: TelephoneRef | null
  session_code: string | null
  language: string | null
  duration_seconds: number
  size_bytes: number | null
  uploaded_by: string | null
  created_at: string
  has_audio: boolean
  is_demo: boolean
  alerts: RecordingAlert[]
}

export interface RecordingPage {
  items: RecordingRow[]
  total: number
  page: number
  page_size: number
  in_progress: number
}

/** An end of the line, or a voice in a mixed recording. Never a person's identity. */
export type Side = 'prison' | 'visitor' | 'speaker_1' | 'speaker_2' | 'unknown'
export type ChannelLayout = 'prison_first' | 'visitor_first' | 'mixed'
export type AudioSource = 'simulated' | 'sip' | 'pbx' | 'recording_system'

export interface TranscriptLine {
  position: number
  start_seconds: number
  end_seconds: number
  /** A `Side`, or a written label on hand-made records. */
  speaker: string | null
  language: string | null
  /** Judged by the letters, most used first. */
  written_in: string[]
  text: string
  translation: string | null
}

export interface Finding {
  category: Category
  priority: Priority
  status: AlertStatus
  alert_code: string
  lines: number[]
  speakers: string[]
  reasoning: string
  uncertainties: string[]
  recommended_review: string | null
  signs: Sign[]
}

export interface Considered {
  lines: number[]
  reason: string
}

/** A possible concern without enough evidence to judge it. It raised no alert. */
export interface Unclear extends Considered {
  category: Category
  signs?: Sign[]
}

export interface RecordingDetail extends RecordingRow {
  summary: string | null
  notice: string | null
  speech_model: string | null
  processing_seconds: number | null
  original_filename: string | null
  authorization_reference: string | null
  waveform: number[] | null
  lines: TranscriptLine[]
  findings: Finding[]
  /** Null on demo records that were written by hand and never analyzed. */
  analysis: {
    engine: string
    failed: boolean
    prompt_version: string | null
    note: string | null
    seconds: number
    created_at: string
    considered: Considered[]
    unclear: Unclear[]
  } | null
}

export interface Quote {
  text: string
  translation: string | null
  start_seconds: number
}

export interface AnalyzedConversation {
  recording_code: string
  title: string
  language: string | null
  duration_seconds: number
  is_demo: boolean
  engine: string
  note: string | null
  summary: string | null
  analyzed_at: string
  findings: {
    alert_code: string
    category: Category
    priority: Priority
    quote: Quote
    reasoning: string
  }[]
  considered: { quote: Quote; reason: string }[]
  unclear: { quote: Quote; reason: string; category: Category }[]
}

/** Administrators get everything. Other roles get the provider and the state only. */
export interface Engine {
  /** Only the state "working" means that the model has really answered. */
  provider: 'ollama' | 'claude' | 'rules'
  is_local: boolean
  model: string | null
  prompt_version: string | null
  memory_gb: number | null
  on_gpu: number | null
  state: 'not_configured' | 'unchecked' | 'working' | 'failing'
  detail: string
  checked_at: string | null
}

export interface Score {
  tp: number
  fp: number
  fn: number
  precision: number | null
  precision_95: [number, number] | null
  recall: number | null
  recall_95: [number, number] | null
  f1: number | null
  false_positive_rate: number | null
}

export interface Evaluation {
  created_at: string
  engine: string
  prompt_version: string | null
  metrics: {
    model: {
      conversations: number
      negative: number
      detection: Score
      emergency_recall: number | null
      emergency_recall_95: [number, number] | null
      per_category: Record<Category, Score>
    }
  }
}

export interface IntelligencePage {
  engine: Engine
  counts: {
    analyzed: number
    failed: number
    flagged: number
    clear: number
    clear_with_strong_wording: number
  }
  items: AnalyzedConversation[]
  total: number
  page: number
  page_size: number
}

export type ComponentStatus = 'operational' | 'degraded' | 'down' | 'not_configured'

export interface SystemHealth {
  status: 'operational' | 'degraded' | 'down'
  checked_at: string
  components: {
    key: string
    label: string
    status: ComponentStatus
    detail: string
    latency_ms: number | null
  }[]
}

export interface LiveSources {
  scenarios: {
    key: string
    title: string
    shows: string
    language: string
    languages: string[]
    two_channels: boolean
    duration_seconds: number
  }[]
  recordings: {
    code: string
    title: string
    language: string | null
    channel_layout: ChannelLayout | null
    duration_seconds: number
    is_demo: boolean
  }[]
  max_minutes: number
  max_sessions: number
}

/**
 * "waiting": a call between two phones that have not both joined yet.
 * "finishing": all audio was heard, and the last of it is still being worked on.
 * "disconnected": the audio feed is gone and the session waits for it.
 */
export type LiveState = 'waiting' | 'running' | 'paused' | 'disconnected' | 'finishing' | 'ended' | 'failed'

export type EndReason =
  | 'finished'
  | 'stopped'
  | 'officer_ended'
  | 'hung_up'
  | 'lost'
  | 'time_limit'
  | 'not_joined'
  | 'cancelled'
  | 'failed'

export type PhoneState = 'waiting' | 'expired' | 'joining' | 'connected' | 'reconnecting' | 'left' | 'not_joined'

/** One end of a call between two phones. */
export interface CallPhone {
  side: Side
  state: PhoneState
  /** What the phone says about its direct line to the other phone. */
  link: 'new' | 'connecting' | 'connected' | 'failed'
  joined_at: string | null
  speaking: boolean
  /** Loudness of the newest seconds, 0 to 1, four for each second. */
  levels: number[]
  interruptions: number
  missing_seconds: number
}

export interface JoiningPlace {
  state: PhoneState
  /** Null while the place is taken or closed. */
  seconds_left: number | null
  /** One QR code for each of `pages`, as rows of "0" and "1". Whoever scans it can join. */
  qr: string[][]
}

export interface Joining {
  /** Addresses of the joining page, one for each network of the computer. */
  pages: string[]
  visitor: JoiningPlace
  prison: JoiningPlace
  /** Opens the prisoner side on this computer. */
  prison_link: string | null
}

/** What the graphics card still owes a call. */
export interface LiveWork {
  transcribing: boolean
  analyzing: boolean
  /** Place in the queue, 1 is next. Null when the call is not waiting. */
  speech_queue: number | null
  analysis_queue: number | null
  behind_seconds: number
  unread_lines: number
  is_urgent: boolean
  /** Seconds from hearing audio to having its text, waiting included. Null before the first one. */
  speech_delay: number | null
  analysis_seconds: number | null
}

export interface LiveRow {
  code: string
  name: string
  kind: 'prerecorded' | 'two_phones'
  /** Empty for prerecorded audio. */
  phones: CallPhone[]
  state: LiveState
  telephone: TelephoneRef | null
  language: string | null
  work: LiveWork | null
  /** Null on older demo sessions, which stored no conversation. */
  recording_code: string | null
  started_by: string | null
  started_at: string
  ended_at: string | null
  end_reason: EndReason | null
  error_message: string | null
  duration_seconds: number | null
  heard_seconds: number | null
  alert_count: number
  can_control: boolean
  is_demo: boolean
}

export interface LiveList {
  active: LiveRow[]
  recent: LiveRow[]
}

export interface LiveAlert extends Finding {
  evidence: string
  evidence_translation: string | null
  start_seconds: number
  end_seconds: number
  analysis_engine: string
}

/** One analysis of the conversation as far as it had been heard. */
export interface Reading {
  heard_seconds: number
  engine: string
  failed: boolean
  note: string | null
  summary: string | null
  seconds: number
  alert_codes: string[]
  considered: Considered[]
  unclear: Unclear[]
}

export interface LiveUpdate extends LiveRow {
  notice: string | null
  chunks_processed: number
  transcribing: boolean
  analyzing: boolean
  /** The line being spoken now. It may still change, so it is not stored or analyzed yet. */
  draft: string | null
  drafts: { side: Side; text: string }[]
  languages: string[]
  /** Transcript lines from this number on. The earlier ones were sent before. */
  lines_from: number
  lines: TranscriptLine[]
  alerts: LiveAlert[]
  readings: Reading[]
}

export interface LiveChannel {
  side: Side
  attribution: 'source_channel' | 'voice_separation' | 'none'
  note: string | null
  waveform: number[] | null
}

export interface LiveDetail extends LiveUpdate {
  waveform: number[] | null
  channels: LiveChannel[]
}

export interface QueueLoad {
  waiting: number
  busy: boolean
  longest_wait_seconds: number
}

export interface LiveLoad {
  speech: QueueLoad
  analysis: QueueLoad
  recordings_waiting: number
  calls: {
    code: string
    telephone_code: string | null
    behind_seconds: number
    speech_delay: number | null
    analysis_seconds: number | null
    is_urgent: boolean
  }[]
  max_sessions: number
  speech_delay_average: number | null
  analysis_seconds_average: number | null
}

/** Null when a figure cannot be read. */
export interface ComputerLoad {
  gpu_name: string | null
  gpu_memory_used_mb: number | null
  gpu_memory_total_mb: number | null
  gpu_percent: number | null
  memory_used_gb: number | null
  memory_total_gb: number | null
}

export interface Facility {
  code: string
  name: string
  place: string
  is_demo: boolean
  telephones: number
  active_calls: number
}

export const TELEPHONE_STATUSES = ['in_call', 'idle', 'disconnected', 'inactive'] as const
export type TelephoneStatus = (typeof TELEPHONE_STATUSES)[number]

/** What a manager types in. The station ID can never be changed afterwards. */
export interface TelephoneFields {
  code: string
  name: string
  prison: string
  block: string
  station_number: string
  location: string
  description: string
  audio_source: AudioSource
  /** Null: nobody has said yet how this station's audio keeps the two sides. */
  channel_layout: ChannelLayout | null
  monitoring_authorized: boolean
  authorization_reference: string
}

export interface NewTelephone extends Omit<TelephoneFields, 'code'> {
  /** Null lets the server give the next free number. */
  code: string | null
  feed_connected: boolean
  is_demo: boolean
}

export interface TelephoneCall
  extends Pick<
    LiveRow,
    | 'code'
    | 'kind'
    | 'phones'
    | 'state'
    | 'started_at'
    | 'heard_seconds'
    | 'duration_seconds'
    | 'language'
    | 'alert_count'
    | 'can_control'
    | 'work'
  > {
  /** Null for roles that may not read conversations. */
  name: string | null
}

export interface Telephone extends TelephoneFields {
  /** What visitors type in. Null for roles that may not see it. */
  access_number: string | null
  is_active: boolean
  feed_connected: boolean
  feed_changed_at: string | null
  is_demo: boolean
  created_at: string
  updated_at: string
  status: TelephoneStatus
  call_count: number
  alert_count: number
  pending_alerts: number
  last_activity_at: string | null
  call: TelephoneCall | null
}

export interface TelephoneList {
  items: Telephone[]
  counts: TelephoneCounts
  areas: { prison: string; block: string }[]
}

export interface TelephoneDetail extends Telephone {
  calls: {
    recording_code: string
    session_code: string | null
    title: string
    source: RecordingRow['source']
    status: RecordingStatus
    language: string | null
    duration_seconds: number
    recorded_at: string
    alert_count: number
    is_demo: boolean
  }[]
}

export interface PlaceReport {
  /** Null for conversations without a registered telephone. */
  telephone_code: string | null
  name: string
  prison: string
  block: string
  conversations: number
  live_calls: number
  minutes: number
  failed: number
  flagged: number
  alerts: number
  urgent: number
  pending: number
}

export interface Report {
  start: string
  end: string
  telephones: PlaceReport[]
  blocks: PlaceReport[]
  categories: {
    category: Category
    total: number
    by_priority: Record<Priority, number>
    by_status: Record<AlertStatus, number>
    confirmed: number
    not_confirmed: number
  }[]
  pending: {
    alert_code: string
    category: Category
    priority: Priority
    telephone_code: string | null
    block: string | null
    assigned_to: string | null
    created_at: string
  }[]
  incidents: {
    code: string
    title: string | null
    status: IncidentStatus
    alert_codes: string[]
    telephone_codes: string[]
    officers: string[]
    events: number
    created_at: string
    resolved_at: string | null
    is_demo: boolean
  }[]
  officers: {
    officer: string
    role: string
    acknowledged: number
    assigned: number
    findings: number
    remarks: number
    escalated: number
    resolved: number
    reopened: number
    incidents_opened: number
    sessions_started: number
  }[] | null
  monitoring: {
    session_code: string
    telephone_code: string | null
    block: string | null
    started_by: string | null
    started_at: string
    ended_at: string | null
    status: 'active' | 'completed' | 'failed'
    end_reason: LiveRow['end_reason']
    heard_seconds: number | null
    alerts: number
    is_demo: boolean
  }[]
}
export type ReportSection = Exclude<keyof Report, 'start' | 'end'>

export interface SecurityLimits {
  session_hours: number
  session_idle_minutes: number
  max_failed_logins: number
  lockout_minutes: number
}

export interface AppSettings {
  security: SecurityLimits
  /** The lowest priority an alert of each category gets. */
  categories: Record<Category, Priority>
  retention: {
    enabled: boolean
    days: number
    due_now: number
    changed_by: string | null
    changed_at: string | null
  }
  speech_model: string
  analysis_model: string | null
  analysis_is_local: boolean
  max_live_sessions: number
  max_live_minutes: number
  max_upload_mb: number
  max_audio_minutes: number
  encryption: string
}

export interface Role {
  name: string
  label: string
  description: string
  permissions: Permission[]
}

export interface AccountFields {
  full_name: string
  role: string
  all_facilities: boolean
  facility_codes: string[]
}

export interface Account extends AccountFields {
  id: number
  username: string
  role_label: string
  designation: string
  is_active: boolean
  is_locked: boolean
  must_change_password: boolean
  open_alerts: number
  created_at: string
  last_login_at: string | null
  is_demo: boolean
}

export interface AdminDashboard {
  roles: { role: string; label: string; active: number; inactive: number }[]
  locked_accounts: number
  must_change_password: number
  signed_in: number
  facilities: number
  telephones: TelephoneCounts
  retention_enabled: boolean
  retention_days: number
  /** The last seven days. */
  security: {
    failed_sign_ins: number
    refused: number
    account_changes: number
    password_changes: number
    settings_changes: number
  }
}

export interface SuperintendentDashboard {
  facilities: {
    code: string | null
    name: string
    telephones: number
    active_calls: number
    open_alerts: number
    urgent_alerts: number
    unassigned_alerts: number
    escalated_alerts: number
  }[]
  active_calls: number
  open_alerts: number
  open_critical: number
  escalated: number
  unassigned: number
  oldest_open_alert: string | null
  open_incidents: number
  awaiting_approval: number
  open_findings: number
}

export interface OfficerDashboard {
  to_acknowledge: number
  in_review: number
  escalated: number
  unassigned: number
  open_incidents: number
  awaiting_approval: number
  open_findings: number
  active_calls: number
  calls_today: number
  reviewed_today: number
}

export interface AnalystDashboard {
  conversations: number
  with_audio: number
  flagged: number
  audio_hours: number
  first: string | null
  last: string | null
  findings: number
  findings_waiting: number
}

/** The same category in several conversations of one telephone. It is not about a person. */
export interface RecurringPattern {
  telephone_code: string
  telephone_name: string
  prison: string
  category: Category
  conversations: number
  weeks: number
  first: string
  last: string
  confirmed: number
  not_confirmed: number
}

export interface Patterns {
  alerts: number
  recurring: RecurringPattern[]
  /** By weekday, Monday first, then by hour. */
  by_hour: number[][]
}

export interface IncidentComparison {
  items: {
    code: string
    title: string
    status: IncidentStatus
    created_at: string
    resolved_at: string | null
    alerts: number
    telephone_codes: string[]
    categories: Category[]
    languages: string[]
    confirmed: number
  }[]
  shared_telephones: string[]
  shared_categories: Category[]
}

export interface NewFinding {
  title: string
  body: string
  recipient_id: number
  recording_codes: string[]
  alert_codes: string[]
}

export interface AnalystFindingRow {
  code: string
  title: string
  author: string
  recipient: string
  facility: string | null
  records: number
  created_at: string
  answered_at: string | null
}

export interface AnalystFindingPage {
  items: AnalystFindingRow[]
  total: number
  page: number
  page_size: number
}

export interface AnalystFinding extends AnalystFindingRow {
  body: string
  recording_codes: string[]
  alert_codes: string[]
  answer: string | null
  answered_by: string | null
  can_answer: boolean
}
