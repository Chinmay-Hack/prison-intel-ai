import type {
  ActionType,
  AlertStatus,
  AudioSource,
  Category,
  ChannelLayout,
  ComponentStatus,
  IncidentEventType,
  IncidentStatus,
  Permission,
  EndReason,
  LiveRow,
  LiveState,
  PhoneState,
  Priority,
  ReviewStatus,
  Side,
  Sign,
  TelephoneStatus,
  Verdict,
} from './types'

/** Shown wherever the AI's own view of a passage is shown. */
export const AI_DISCLAIMER =
  'AI alerts are indications for review, not proof. Officer verification is required.'

export const CATEGORY_LABEL: Record<Category, string> = {
  threatening_statement: 'Threatening statement',
  abusive_language: 'Abusive language',
  intimidation_coercion: 'Intimidation or coercion',
  planned_violence: 'Planned violence',
  escape_discussion: 'Escape-related talk',
  prohibited_activity: 'Prohibited activity',
  emergency_distress: 'Emergency or distress',
}

export const PRIORITY_LABEL: Record<Priority, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
}

/** Priority colours, light enough to be seen on navy. */
export const PRIORITY_ON_DARK: Record<Priority, string> = {
  critical: 'bg-[#e0506c]',
  high: 'bg-[#f08a55]',
  medium: 'bg-[#f0c44c]',
  low: 'bg-[#7ea6fa]',
}

export const STATUS_LABEL: Record<AlertStatus, string> = {
  pending: 'Pending review',
  acknowledged: 'Acknowledged',
  escalated: 'Escalated',
  resolved: 'Resolved',
}

export const INCIDENT_STATUS_LABEL: Record<IncidentStatus, string> = {
  open: 'Open',
  in_progress: 'In progress',
  resolved: 'Resolved',
}

const LIVE_LABEL: Record<LiveState, string> = {
  waiting: 'Waiting for participants',
  running: 'Running',
  paused: 'Paused',
  disconnected: 'Feed disconnected',
  finishing: 'Finishing',
  ended: 'Finished',
  failed: 'Failed',
}

type Shown = Pick<LiveRow, 'state' | 'end_reason'> & Partial<Pick<LiveRow, 'kind' | 'phones'>>

export function liveStateLabel({ state, end_reason, kind, phones }: Shown) {
  if (state === 'ended' && end_reason) return END_LABEL[end_reason]
  if (kind !== 'two_phones') return LIVE_LABEL[state]
  const visitor = phones?.find((phone) => phone.side === 'visitor')?.state
  if (state === 'waiting')
    return visitor === 'joining' || visitor === 'connected'
      ? 'Visitor joined, waiting for the prisoner side'
      : 'Waiting for Visitor'
  if (state === 'running') return visitor === 'connected' ? 'Connected' : 'Visitor lost the connection'
  return state === 'finishing' ? 'Ended, finishing the transcript' : LIVE_LABEL[state]
}

export const END_LABEL: Record<EndReason, string> = {
  finished: 'Finished',
  stopped: 'Stopped early',
  officer_ended: 'Ended by the officer',
  hung_up: 'Ended by a participant',
  lost: 'Ended, connection lost',
  time_limit: 'Ended at the time limit',
  not_joined: 'Nobody joined in time',
  cancelled: 'Cancelled',
  failed: 'Failed',
}

export const PHONE_STATE_LABEL: Record<PhoneState, string> = {
  waiting: 'Waiting to join',
  expired: 'Time to join is over',
  joining: 'Joining',
  connected: 'Connected',
  reconnecting: 'Connection lost, trying again',
  left: 'Left the call',
  not_joined: 'Never joined',
}

export const TELEPHONE_STATUS_LABEL: Record<TelephoneStatus, string> = {
  in_call: 'In a call',
  idle: 'Available',
  disconnected: 'Feed disconnected',
  inactive: 'Inactive',
}

export const SIDE_LABEL: Record<Side, string> = {
  prison: 'Speaker A, prisoner side',
  visitor: 'Speaker B, visitor side',
  speaker_1: 'Speaker 1',
  speaker_2: 'Speaker 2',
  unknown: 'Speaker unknown',
}

export const SIDE_HEADING: Record<Side, { english: string; kannada: string }> = {
  prison: { english: 'SPEAKER A / PRISONER SIDE', kannada: 'ಜೈಲಿನ ಕಡೆ / ಕೈದಿ' },
  visitor: { english: 'SPEAKER B / VISITOR SIDE', kannada: 'ಹೊರಗಿನ ಕಡೆ / ಕರೆ ಮಾಡಿದವರು' },
  speaker_1: { english: 'SPEAKER 1', kannada: 'ಧ್ವನಿ 1' },
  speaker_2: { english: 'SPEAKER 2', kannada: 'ಧ್ವನಿ 2' },
  unknown: { english: 'SPEAKER UNKNOWN', kannada: 'ಯಾರ ಧ್ವನಿ ಎಂದು ತಿಳಿದಿಲ್ಲ' },
}

/** Null for a label somebody wrote by hand, which is shown as it is. */
export const sideOf = (speaker: string): Side | null =>
  speaker in SIDE_LABEL ? (speaker as Side) : null

export const AUDIO_SOURCE_LABEL: Record<AudioSource, string> = {
  simulated: 'Simulated feed',
  sip: 'SIP / VoIP line (not built)',
  pbx: 'Telephone exchange, PBX (not built)',
  recording_system: 'Recording system (not built)',
}

export const LAYOUT_LABEL: Record<ChannelLayout, string> = {
  prison_first: 'Two channels, prison side first',
  visitor_first: 'Two channels, outside caller first',
  mixed: 'One channel, both people mixed',
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  confirmed: 'Concern confirmed',
  not_confirmed: 'Concern not confirmed',
  unclear: 'Unclear',
}

export const REVIEW_STATUS_LABEL: Record<ReviewStatus, string> = {
  ai_observation: 'AI observation',
  requires_review: 'Requires officer review',
  officer_verified: 'Officer verified',
  not_substantiated: 'Not substantiated',
}

export const SIGN_LABEL: Record<Sign, string> = {
  indirect_reference: 'A word that seems to stand for something else',
  unusual_arrangement: 'An arrangement that does not fit the stated purpose',
  repeated_reference: 'An expression that comes back and becomes clearer',
  contradiction: 'Does not fit what was said earlier in the call',
  coordination: 'The two sides divide up tasks or wait for a signal',
  veiled_pressure: 'Pressure in polite or harmless words',
}

/** Reads as "<person> <verb> <alert id>". */
export const ACTION_VERB: Record<ActionType, string> = {
  created: 'raised',
  acknowledged: 'acknowledged',
  assigned: 'assigned',
  remark_added: 'added a remark to',
  escalated: 'escalated',
  reviewed: 'recorded a finding on',
  resolved: 'resolved',
  reopened: 'reopened',
  linked: 'linked',
  unlinked: 'unlinked',
  updated: 'updated',
}

/** Reads as "<person> <verb> <incident id>". */
export const INCIDENT_VERB: Record<IncidentEventType, string> = {
  created: 'opened',
  alert_linked: 'linked an alert to',
  alert_unlinked: 'unlinked an alert from',
  officers_changed: 'changed the officers on',
  remark_added: 'added a remark to',
  started: 'started work on',
  closure_requested: 'asked to close',
  returned: 'asked for further investigation of',
  resolved: 'resolved',
  reopened: 'reopened',
}

const words = (value: string) => value.replaceAll('_', ' ')

/** An audit entry's action: "alert.remark_added" becomes "Alert remark added". */
export function actionLabel(action: string): string {
  const text = words(action.replace('auth.', '').replace('.', ' '))
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export const PERMISSION_LABEL: Record<Permission, string> = {
  'dashboard.view': 'Own dashboard and the telephone list',
  'live.view': 'Follow calls in progress',
  'monitoring.manage': 'Start calls and control them',
  'recordings.upload': 'Upload recorded audio',
  'transcripts.view': 'Read transcripts and listen to audio',
  'intelligence.view': 'See how the AI read past conversations',
  'alerts.view': 'See alerts and incidents',
  'alerts.review': 'Take part in reviews',
  'alerts.respond': 'Acknowledge, escalate and open incidents',
  'alerts.assign': 'Assign work, decide escalations, approve closures',
  'analysis.run': 'Study patterns and compare incidents',
  'findings.submit': 'Send analyst findings',
  'findings.receive': 'Receive and answer findings',
  'reports.view': 'View and export reports',
  'performance.view': "See each officer's work in reports",
  'telephones.manage': 'Manage facilities and telephones',
  'users.manage': 'Manage accounts and roles',
  'settings.manage': 'Change AI, security and retention settings',
  'audit.view': 'Read the audit trail',
}

export const COMPONENT_STATUS_LABEL: Record<ComponentStatus, string> = {
  operational: 'Working',
  degraded: 'Needs attention',
  down: 'Down',
  not_configured: 'Not set up',
}

/** Says plainly who or what produced an analysis. */
export function engineLabel(engine: string): string {
  if (engine === 'demo-seed') return 'Written by hand for this demo'
  if (engine === 'development-rules') return 'Development rules, not AI'
  if (engine === 'none') return 'Not analyzed, no speech found'
  if (engine === 'emergency-phrases') return 'Fixed emergency phrases, not AI'
  return engine.startsWith('claude') ? `Cloud AI model ${engine}` : `Local AI model ${engine}`
}

const LANGUAGE_NAMES: Record<string, string> = { kn: 'Kannada', en: 'English', hi: 'Hindi' }

export function languageLabel(code: string | null): string {
  if (!code) return 'Unknown'
  return LANGUAGE_NAMES[code] ?? code.toUpperCase()
}

export const SOURCE_LABEL = {
  upload: 'Recording',
  simulated_live: 'Prerecorded demonstration',
  authorized_live: 'Call between two phones',
}
