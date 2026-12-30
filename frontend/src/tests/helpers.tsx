import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse } from 'axios'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'
import { App } from '@/App'
import { ME_KEY } from '@/features/auth/use-auth'
import { api } from '@/lib/api'
import type {
  Telephone,
  AlertDetail,
  AlertRow,
  Engine,
  IncidentDetail,
  LiveAlert,
  LiveDetail,
  Permission,
  RecordingDetail,
  User,
} from '@/lib/types'

/** The same matrix as backend/app/core/permissions.py. */
const ROLES: Record<string, { id: number; name: string; permissions: Permission[] }> = {
  officer: {
    id: 1,
    name: 'Kavya Hegde',
    permissions: [
      'alerts.respond',
      'alerts.review',
      'alerts.view',
      'dashboard.view',
      'findings.receive',
      'live.view',
      'monitoring.manage',
      'recordings.upload',
      'transcripts.view',
    ],
  },
  superintendent: {
    id: 2,
    name: 'Arvind Kulkarni',
    permissions: [
      'alerts.assign',
      'alerts.review',
      'alerts.view',
      'dashboard.view',
      'findings.receive',
      'intelligence.view',
      'live.view',
      'performance.view',
      'reports.view',
      'transcripts.view',
    ],
  },
  admin: {
    id: 4,
    name: 'Demo Admin',
    permissions: [
      'audit.view',
      'dashboard.view',
      'performance.view',
      'reports.view',
      'settings.manage',
      'telephones.manage',
      'users.manage',
    ],
  },
  analyst: {
    id: 3,
    name: 'Nisha Rao',
    permissions: [
      'alerts.view',
      'analysis.run',
      'dashboard.view',
      'findings.submit',
      'intelligence.view',
      'reports.view',
      'transcripts.view',
    ],
  },
}
export type RoleName = 'admin' | 'officer' | 'superintendent' | 'analyst'

const LOCAL = ['alertExportUrl', 'reportUrl', 'recordingAudioUrl', 'liveStreamUrl', 'photoUrl']

/** Opens the real app at a path. Any request a test did not expect fails loudly. */
export function open(path: string, role: RoleName, replies: Partial<typeof api> = {}) {
  const calls = api as unknown as Record<string, (...args: unknown[]) => unknown>
  for (const name of Object.keys(calls))
    if (!LOCAL.includes(name))
      vi.spyOn(calls, name).mockRejectedValue(new Error(`Unexpected request: ${name}`))
  vi.spyOn(api, 'health').mockResolvedValue({
    status: 'operational',
    checked_at: '2026-12-29T10:00:00Z',
    components: [],
  })
  vi.spyOn(api, 'notices').mockResolvedValue({ unread: 0, newest: null, urgent: [] })
  vi.spyOn(api, 'markRead').mockResolvedValue({ unread: 0, newest: null, urgent: [] })
  for (const [name, reply] of Object.entries(replies))
    vi.spyOn(calls, name).mockImplementation(reply as (...args: unknown[]) => unknown)

  const { id, name, permissions } = ROLES[role]
  const user: User = {
    id,
    username: role,
    full_name: name,
    role,
    role_label: role,
    permissions,
    is_demo: true,
    photo_changed_at: null,
    must_change_password: false,
    all_facilities: true,
    facilities: [],
  }
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 15_000 } },
  })
  client.setQueryData(ME_KEY, user)
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

/** What the server sends when it refuses a step. */
export function refusal(status: number, detail: string) {
  return new AxiosError('refused', undefined, undefined, undefined, {
    status,
    data: { detail },
  } as AxiosResponse)
}

export function telephone(changes: Partial<Telephone> = {}): Telephone {
  return {
    code: 'PHONE-001',
    name: 'Block A telephone A-01',
    prison: 'Demo North',
    block: 'Block A',
    station_number: 'A-01',
    access_number: null,
    location: 'Call booth 2',
    description: '',
    audio_source: 'simulated',
    channel_layout: 'prison_first',
    is_active: true,
    feed_connected: true,
    feed_changed_at: null,
    monitoring_authorized: true,
    authorization_reference: 'DEMO',
    is_demo: true,
    created_at: '2026-12-29T10:00:00Z',
    updated_at: '2026-12-29T10:00:00Z',
    status: 'idle',
    call_count: 3,
    alert_count: 1,
    pending_alerts: 1,
    last_activity_at: null,
    call: null,
    ...changes,
  }
}

export const telephones = async (...items: Telephone[]) => ({
  items,
  counts: { total: 9, active: 8, inactive: 1, connected: 7, disconnected: 1, calls: 2 },
  areas: [{ prison: 'Demo North', block: 'Block A' }],
})

export function alertRow(changes: Partial<AlertRow> = {}): AlertRow {
  return {
    code: 'ALT-1',
    recording_code: 'REC-1',
    recording_title: 'Call booth test',
    location: 'Call booth 2',
    telephone: telephone(),
    session_code: 'LIVE-1',
    call_active: false,
    language: 'en',
    category: 'threatening_statement',
    priority: 'high',
    status: 'pending',
    evidence: 'You will regret it.',
    evidence_translation: null,
    evidence_restricted: false,
    unread: false,
    start_seconds: 8,
    end_seconds: 11,
    speakers: ['prison'],
    assigned_to: null,
    verdict: null,
    review_status: 'requires_review',
    incident_code: null,
    created_at: '2026-12-29T10:00:00Z',
    is_demo: true,
    ...changes,
  }
}

export function alertDetail(changes: Partial<AlertDetail> = {}): AlertDetail {
  return {
    ...alertRow(),
    signs: [],
    assessments: [],
    assigned_officer: null,
    acknowledged: null,
    officer_findings: [],
    remarks: [],
    incident: null,
    allowed_steps: ['acknowledge', 'assign', 'remark', 'escalate'],
    reasoning: 'A direct threat with a stated time.',
    uncertainties: ['It could be a joke.'],
    recommended_review: 'Listen to how the other person reacts.',
    analysis_engine: 'qwen3:4b',
    provenance: {
      engine: 'qwen3:4b',
      is_ai: true,
      prompt_version: 'local-1',
      analyzed_at: '2026-12-29T10:00:00Z',
      model_confidence: 0.8,
      transcription_clarity: 0.93,
      context_completeness: 'so_far',
      evidence_line_count: 1,
      context_lines: [0],
      session_code: 'LIVE-1',
    },
    requires_human_review: true,
    actions: [
      {
        id: 1,
        action: 'created',
        actor: null,
        from_status: null,
        to_status: null,
        note: null,
        created_at: '2026-12-29T10:00:00Z',
      },
    ],
    ...changes,
  }
}

export function recording(changes: Partial<RecordingDetail> = {}): RecordingDetail {
  const line = (position: number, text: string, speaker: string | null = null) => ({
    position,
    start_seconds: position * 4,
    end_seconds: position * 4 + 3,
    speaker,
    language: 'en',
    written_in: ['en'],
    text,
    translation: null,
  })
  return {
    code: 'REC-1',
    title: 'Call booth test',
    source: 'upload',
    status: 'completed',
    stage: null,
    progress: null,
    error_message: null,
    location: 'Call booth 2',
    telephone: null,
    session_code: null,
    language: 'en',
    duration_seconds: 30,
    size_bytes: 1000,
    uploaded_by: 'Kavya Hegde',
    created_at: '2026-12-29T10:00:00Z',
    has_audio: true,
    is_demo: true,
    alerts: [],
    summary: null,
    notice: null,
    speech_model: 'test',
    processing_seconds: 1,
    original_filename: 'a.wav',
    authorization_reference: 'TEST',
    waveform: [0, 1, 0],
    lines: ['Hello.', 'Listen to me.', 'You will regret it.', 'Leave me alone.', 'Fine.', 'Bye.'].map(
      (text, i) => line(i, text, i % 2 ? 'Speaker 2' : 'Speaker 1'),
    ),
    findings: [
      {
        category: 'threatening_statement',
        priority: 'high',
        status: 'pending',
        alert_code: 'ALT-1',
        lines: [2],
        speakers: [],
        reasoning: '',
        uncertainties: [],
        recommended_review: null,
        signs: [],
      },
    ],
    analysis: null,
    ...changes,
  }
}

export function incident(changes: Partial<IncidentDetail> = {}): IncidentDetail {
  return {
    code: 'INC-1',
    title: 'Repeated threats',
    status: 'in_progress',
    priority: 'high',
    alert_count: 2,
    open_alerts: 1,
    officers: [{ id: 1, full_name: 'Kavya Hegde', role_label: 'Officer' }],
    created_by: 'Kavya Hegde',
    created_at: '2026-12-29T10:00:00Z',
    updated_at: '2026-12-29T10:00:00Z',
    is_demo: true,
    description: '',
    resolved_at: null,
    alerts: [alertRow(), alertRow({ code: 'ALT-2', status: 'resolved', verdict: 'confirmed' })],
    events: [],
    closure_requested_at: null,
    allowed_steps: ['link', 'unlink', 'remark', 'request_closure'],
    ...changes,
  }
}

export function engine(changes: Partial<Engine> = {}): Engine {
  return {
    provider: 'rules',
    is_local: true,
    model: null,
    prompt_version: null,
    memory_gb: null,
    on_gpu: null,
    state: 'not_configured',
    detail: 'AI is switched off.',
    checked_at: null,
    ...changes,
  }
}

export const spoken = (texts: string[], from = 0) =>
  texts.map((text, i) => ({
    position: from + i,
    start_seconds: (from + i) * 4,
    end_seconds: (from + i) * 4 + 3,
    speaker: null,
    language: null,
    written_in: [],
    text,
    translation: null,
  }))

export function liveAlert(changes: Partial<LiveAlert> = {}): LiveAlert {
  return {
    alert_code: 'ALT-9',
    category: 'planned_violence',
    priority: 'critical',
    status: 'pending',
    lines: [2],
    speakers: ['prison'],
    reasoning: 'They agree on a place and on who holds the door.',
    uncertainties: ['Nobody is named.'],
    recommended_review: 'Listen for the place and the time.',
    signs: [],
    evidence: 'Then we corner him.',
    evidence_translation: null,
    start_seconds: 8,
    end_seconds: 11,
    analysis_engine: 'qwen3:4b',
    ...changes,
  }
}

export function liveSession(changes: Partial<LiveDetail> = {}): LiveDetail {
  return {
    code: 'LIVE-1',
    name: 'Kitchen call',
    kind: 'prerecorded',
    phones: [],
    state: 'running',
    telephone: telephone(),
    work: null,
    recording_code: 'REC-9',
    started_by: 'Kavya Hegde',
    started_at: '2026-12-29T10:00:00Z',
    ended_at: null,
    end_reason: null,
    error_message: null,
    duration_seconds: 40,
    heard_seconds: 5,
    alert_count: 0,
    can_control: true,
    is_demo: true,
    language: 'en',
    notice: null,
    chunks_processed: 1,
    transcribing: false,
    analyzing: false,
    draft: null,
    drafts: [],
    languages: ['en'],
    lines_from: 0,
    lines: [],
    alerts: [],
    readings: [],
    waveform: [0.1, 0.5, 0.2],
    channels: [],
    ...changes,
  }
}
