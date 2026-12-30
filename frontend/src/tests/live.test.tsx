import { act, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '@/lib/api'
import type { LiveDetail, LiveUpdate } from '@/lib/types'
import { engine, liveAlert, liveSession, open, refusal, spoken, telephone, telephones } from './helpers'

const LABEL = 'SIMULATED LIVE MONITORING — PRERECORDED AUDIO'

/** Stands in for the browser's WebSocket, so a test can speak as the server. */
class FakeSocket {
  static all: FakeSocket[] = []
  static get last() {
    return FakeSocket.all.at(-1)!
  }
  onopen?: () => void
  onmessage?: (message: { data: string }) => void
  onclose?: () => void
  closed = false
  url: string
  constructor(url: string) {
    this.url = url
    FakeSocket.all.push(this)
    queueMicrotask(() => act(() => this.onopen?.()))
  }
  /** Resolves once the screen has taken the message in. */
  send(update: Partial<LiveUpdate>) {
    return act(async () => {
      this.onmessage?.({ data: JSON.stringify(liveSession(update as Partial<LiveDetail>)) })
      await new Promise((resolve) => setTimeout(resolve))
    })
  }
  drop() {
    act(() => this.onclose?.())
  }
  close() {
    this.closed = true
  }
}

beforeEach(() => {
  FakeSocket.all = []
  vi.stubGlobal('WebSocket', FakeSocket)
})

const lines = () =>
  screen
    .getAllByRole('list')
    .find((list) => /^\d+ lines?$/.test(list.getAttribute('aria-label') ?? ''))!
const texts = () =>
  within(lines())
    .getAllByRole('listitem')
    .map((item) => item.textContent?.replace(/^[\d:]+/, '').replace('Cited as evidence', ''))

const sources = async () => ({
  scenarios: [
    { key: 'A', title: 'Workshop call', shows: 'A threat in context.', language: 'en', languages: ['en'], two_channels: false, duration_seconds: 28 },
    { key: 'D', title: 'Kitchen call', shows: 'Only clear later.', language: 'kn', languages: ['kn'], two_channels: true, duration_seconds: 43 },
  ],
  recordings: [
    { code: 'REC-5', title: 'Test upload', language: 'en', channel_layout: null, duration_seconds: 30, is_demo: true },
  ],
  max_minutes: 15,
  max_sessions: 3,
})

const work = {
  transcribing: true,
  analyzing: false,
  speech_queue: null,
  analysis_queue: null,
  behind_seconds: 3,
  unread_lines: 0,
  is_urgent: false,
  speech_delay: 6.2,
  analysis_seconds: 4,
}
const call = (changes = {}) => ({ ...liveSession(), work, ...changes })

describe('several telephones at once', () => {
  it('shows each call on its own card, and says honestly who waits', async () => {
    const steps: string[] = []
    const user = open('/live', 'officer', {
      engine: async () => engine(),
      liveSessions: async () => ({ active: [], recent: [] }),
      telephones: () =>
        telephones(
          telephone({ status: 'in_call', call: call({ alert_count: 2 }) }),
          telephone({
            code: 'PHONE-002',
            status: 'in_call',
            call: call({
              code: 'LIVE-2',
              name: 'Kannada call',
              language: 'kn',
              work: { ...work, transcribing: false, speech_queue: 2, behind_seconds: 14.2, unread_lines: 3 },
            }),
          }),
          telephone({ code: 'PHONE-003', feed_connected: false, status: 'disconnected' }),
          telephone({ code: 'PHONE-004', is_active: false, status: 'inactive' }),
        ),
      liveStep: async (code, step) => {
        steps.push(`${code} ${step}`)
        return liveSession()
      },
    })
    const first = await screen.findByRole('listitem', { name: 'PHONE-001' })
    const second = screen.getByRole('listitem', { name: 'PHONE-002' })
    expect(first).toHaveTextContent('2 alerts to review')
    expect(first).toHaveTextContent('Transcribing')
    expect(first).not.toHaveTextContent('Kannada call')
    expect(second).toHaveTextContent('Kannada call')
    expect(second).toHaveTextContent('Transcription: waiting, 1 call ahead')
    expect(second).toHaveTextContent('14 s behind the call. No audio is lost.')
    expect(second).toHaveTextContent('3 lines not analyzed yet')
    expect(screen.getByRole('button', { name: 'Start a call on PHONE-003' })).toBeDisabled()
    expect(screen.queryByRole('listitem', { name: 'PHONE-004' })).toBeNull()
    await user.click(within(second).getByRole('button', { name: 'Pause' }))
    expect(steps).toEqual(['LIVE-2 pause'])
  })

  it('explains a lost feed inside the call', async () => {
    open('/live/LIVE-1', 'officer', {
      liveSession: async () => liveSession({ state: 'disconnected' }),
    })
    expect(await screen.findByText(/audio feed of PHONE-001 is disconnected/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Pause' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Stop' })).toBeEnabled()
  })
})

describe('choosing a conversation', () => {
  it('starts the chosen scenario on a telephone and opens it, clearly labelled', async () => {
    let calling = false
    const startLive = vi.fn(async () => {
      calling = true
      return liveSession()
    })
    const user = open('/demo', 'officer', {
      liveSources: sources,
      engine: async () => engine(),
      liveSessions: async () => ({ active: [], recent: [] }),
      liveSession: async () => liveSession(),
      telephones: () => telephones(telephone(calling ? { status: 'in_call', call: call() } : {})),
      startLive,
    })
    expect(await screen.findByText(LABEL)).toBeVisible()
    await user.click(await screen.findByRole('button', { name: 'Play a recording on PHONE-001' }))
    await user.click(await screen.findByRole('radio', { name: /D. Kitchen call/ }))
    await user.click(screen.getByRole('button', { name: 'Play recording' }))
    expect(startLive).toHaveBeenCalledWith({ telephone_code: 'PHONE-001', scenario: 'D' })
    await user.click(await screen.findByRole('link', { name: 'Open the call' }))
    const heading = await screen.findByRole('heading', { name: 'Kitchen call' })
    expect(screen.getByText(LABEL)).toBeVisible()
    expect(heading).toBeVisible()
    expect(screen.queryByText('DEMO DATA')).toBeNull()
  })

  it('starts an uploaded recording, and explains a refusal', async () => {
    const startLive = vi.fn().mockRejectedValue(refusal(409, '3 sessions are already running.'))
    const user = open('/demo', 'officer', {
      liveSources: sources,
      engine: async () => engine(),
      liveSessions: async () => ({ active: [liveSession()], recent: [] }),
      telephones: () => telephones(telephone()),
      startLive,
    })
    await user.click(await screen.findByRole('button', { name: 'Play a recording on PHONE-001' }))
    await user.click(await screen.findByRole('radio', { name: /An uploaded recording/ }))
    await user.click(screen.getByRole('button', { name: 'Play recording' }))
    expect(startLive).toHaveBeenCalledWith({
      telephone_code: 'PHONE-001',
      recording_code: 'REC-5',
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('3 sessions are already running.')
  })

  it.each(['/live', '/live/LIVE-1', '/demo'])('an analyst cannot open %s', async (path) => {
    open(path, 'analyst')
    expect(await screen.findByText(/Your role does not have access/)).toBeVisible()
    for (const call of [api.liveSession, api.liveSessions, api.liveSources, api.engine])
      expect(call).not.toHaveBeenCalled()
    expect(FakeSocket.all).toHaveLength(0)
  })
})

describe('the AI status for officers', () => {
  const show = (changes: Parameters<typeof engine>[0]) =>
    open('/live', 'officer', {
      liveSources: sources,
      engine: async () => engine(changes),
      liveSessions: async () => ({ active: [], recent: [] }),
      telephones: () => telephones(),
    })

  it('is short while the AI works', async () => {
    show({ provider: 'ollama', state: 'working', model: 'qwen3:4b', memory_gb: 3.1, on_gpu: 1 })
    expect(await screen.findByRole('heading', { name: 'AI Monitoring Active' })).toBeVisible()
    expect(screen.getByText('Connected')).toBeVisible()
    expect(screen.getByText('Local AI analysis is monitoring conversations.')).toBeVisible()
    expect(screen.queryByText(/qwen3|Ollama|GPU|GB/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Test again' })).toBeNull()
  })

  it.each([
    [{ provider: 'ollama', state: 'failing' }, 'AI Monitoring Not Active', /not analyzed/],
    [{ provider: 'ollama', state: 'unchecked' }, 'AI Monitoring Starting', /not answered yet/],
    [{}, 'AI Monitoring Off', /fixed patterns/],
  ] as const)('never claims to work when it does not: %o', async (changes, title, text) => {
    show(changes)
    expect(await screen.findByRole('heading', { name: title })).toBeVisible()
    expect(screen.getByText('Disconnected')).toBeVisible()
    expect(screen.getByText(text)).toBeVisible()
  })

  it('says so when the status cannot be read', async () => {
    open('/live', 'officer', {
      liveSessions: async () => ({ active: [], recent: [] }),
      telephones: () => telephones(),
    })
    expect(await screen.findByRole('heading', { name: 'AI Status Unknown' })).toBeVisible()
    expect(screen.getByText('Disconnected')).toBeVisible()
  })

  it('warns when a cloud model was chosen', async () => {
    show({ provider: 'claude', is_local: false, state: 'working' })
    expect(await screen.findByText(/transcripts leave this computer/)).toBeVisible()
  })
})

describe('System Health for administrators', () => {
  const show = (changes: Parameters<typeof engine>[0], checkEngine?: typeof api.checkEngine) =>
    open('/system-health', 'admin', {
      engine: async () => engine(changes),
      computerLoad: async () => ({
        gpu_name: 'Test card',
        gpu_percent: 80,
        gpu_memory_used_mb: 6144,
        gpu_memory_total_mb: 8192,
        memory_used_gb: null,
        memory_total_gb: null,
      }),
      ...(checkEngine && { checkEngine }),
    })

  it('says that rules are in use when AI is switched off', async () => {
    show({})
    expect(
      await screen.findByRole('heading', { name: 'Development rules are in use, not AI' }),
    ).toBeVisible()
    expect(screen.queryByRole('heading', { name: /Ollama is connected/ })).toBeNull()
  })

  it('claims AI only after the model has answered', async () => {
    const local = { provider: 'ollama', model: 'qwen3:4b' } as const
    const user = show({ ...local, state: 'unchecked', detail: 'Not answered yet.' }, async () =>
      engine({ ...local, state: 'failing', detail: 'Ollama is not running on this computer.' }),
    )
    expect(await screen.findByRole('heading', { name: /has not answered yet/ })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Test again' }))
    expect(await screen.findByRole('heading', { name: /conversations are not analyzed/ })).toBeVisible()
    expect(screen.getByText('Ollama is not running on this computer.')).toBeVisible()
    expect(screen.getByText(/Nothing\s+replaces the AI analysis/)).toBeVisible()

    vi.mocked(api.checkEngine).mockResolvedValue(
      engine({ ...local, state: 'working', memory_gb: 3.6, on_gpu: 1 }),
    )
    await user.click(screen.getByRole('button', { name: 'Test again' }))
    expect(await screen.findByRole('heading', { name: /runs on this computer/ })).toBeVisible()
    expect(screen.getByText(/3.6 GB in memory, 100% on the GPU/)).toBeVisible()
  })

  it('warns when a cloud model was chosen', async () => {
    show({ provider: 'claude', is_local: false, model: 'claude-opus-5-6', state: 'working' })
    expect(
      await screen.findByRole('heading', { name: /transcripts leave this computer/ }),
    ).toBeVisible()
  })

  it('shows the use of the computer, and does not invent what cannot be read', async () => {
    show({})
    expect(await screen.findByText('80%')).toBeVisible()
    expect(screen.getByText('6.0 of 8.0 GB')).toBeVisible()
    expect(screen.getByText('Cannot be read')).toBeVisible()
  })
})

describe('following a session', () => {
  it('adds lines as they are heard and announces an alert before the end', async () => {
    open('/live/LIVE-1', 'officer', { liveSession: async () => liveSession() })
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1))
    expect(FakeSocket.last.url).toMatch(/^ws:.*\/api\/live\/LIVE-1\/stream$/)

    await FakeSocket.last.send({ lines: spoken(['Is it ready?']), draft: 'Yes, the big', transcribing: true })
    expect(texts()).toEqual(['Is it ready?'])
    expect(screen.getByText(/Yes, the big/)).toBeVisible()
    expect(screen.getByText('Transcribing the latest audio')).toBeVisible()
    expect(screen.getByText(/Voices are not told apart/)).toBeVisible()

    const early = {
      heard_seconds: 9, failed: false,
      engine: 'qwen3:4b',
      note: null,
      summary: 'Two people talk about a kitchen.',
      seconds: 1,
      alert_codes: [],
      considered: [],
      unclear: [
        { category: 'prohibited_activity' as const, lines: [1], reason: 'The item is not named.' },
      ],
    }
    await FakeSocket.last.send({
      lines_from: 1,
      lines: spoken(['Yes, the big pots are out.'], 1),
      readings: [early],
    })
    expect(texts()).toEqual(['Is it ready?', 'Yes, the big pots are out.'])
    expect(screen.getByRole('heading', { name: 'No concern raised so far' })).toBeVisible()
    expect(screen.getByText('The item is not named.')).toBeVisible()
    expect(screen.queryByRole('alert')).toBeNull()

    await FakeSocket.last.send({
      lines_from: 2,
      lines: spoken(['Then we corner him.'], 2),
      alerts: [liveAlert()],
      readings: [early, { ...early, heard_seconds: 14, failed: false, alert_codes: ['ALT-9'], unclear: [] }],
    })
    expect(screen.getByRole('alert')).toHaveTextContent('New alert: Planned violence')
    expect(screen.getByRole('link', { name: 'Review alert' })).toHaveAttribute('href', '/alerts/ALT-9')
    const finding = screen.getByRole('heading', { name: 'Planned violence' }).closest('article')!
    for (const text of [
      'NOT VERIFIED',
      'Critical',
      'Then we corner him.',
      '00:08 to 00:11',
      'Speaker A, prisoner side',
      'They agree on a place',
      'Nobody is named.',
      'Listen for the place and the time.',
    ])
      expect(finding).toHaveTextContent(text)
    expect(within(lines()).getAllByText('Cited as evidence')).toHaveLength(1)
    expect(screen.getByText('Something noticed, but not enough evidence')).toBeVisible()
    expect(screen.getByText('Concern found: ALT-9')).toBeVisible()

    await FakeSocket.last.send({ lines_from: 3, state: 'ended', end_reason: 'finished', alerts: [liveAlert()] })
    expect(await screen.findByRole('link', { name: /Play back/ })).toHaveAttribute(
      'href',
      '/transcripts/REC-9',
    )
    expect(texts()).toHaveLength(3)
    expect(screen.queryByRole('button', { name: 'Stop' })).toBeNull()
    expect(FakeSocket.last.closed).toBe(true)
  })

  it('does not announce alerts that were there before, and can be dismissed', async () => {
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => liveSession({ lines: spoken(['A', 'B', 'C']), alerts: [liveAlert()] }),
    })
    await screen.findByText('NOT VERIFIED')
    expect(screen.queryByRole('alert')).toBeNull()
    await FakeSocket.last.send({
      lines_from: 3,
      alerts: [liveAlert(), liveAlert({ alert_code: 'ALT-10', category: 'emergency_distress' })],
    })
    expect(screen.getByRole('alert')).toHaveTextContent('Emergency or distress')
    await user.click(screen.getByRole('button', { name: 'Dismiss notification' }))
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('pauses, resumes and stops', async () => {
    const steps: string[] = []
    const states = { pause: 'paused', resume: 'running', stop: 'finishing' } as const
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => liveSession(),
      liveStep: async (_, step) => {
        steps.push(step)
        return liveSession({ state: states[step] })
      },
    })
    await user.click(await screen.findByRole('button', { name: 'Pause' }))
    await user.click(await screen.findByRole('button', { name: 'Resume' }))
    await user.click(await screen.findByRole('button', { name: 'Pause' }))
    await user.click(await screen.findByRole('button', { name: 'Stop' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Stop' })).toBeNull())
    expect(steps).toEqual(['pause', 'resume', 'pause', 'stop'])
  })

  it('shows a refused step, and gives a colleague no controls', async () => {
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => liveSession(),
      liveStep: vi.fn().mockRejectedValue(refusal(409, 'This session has ended.')),
    })
    await user.click(await screen.findByRole('button', { name: 'Pause' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('This session has ended.')

    await FakeSocket.last.send({ can_control: false })
    expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull()
    expect(screen.getByText(/Only Kavya Hegde or a senior officer/)).toBeVisible()
  })

  it('reconnects after a lost connection without repeating or losing lines', async () => {
    let stored = liveSession()
    open('/live/LIVE-1', 'officer', { liveSession: async () => stored })
    await waitFor(() => expect(FakeSocket.all).toHaveLength(1))
    await FakeSocket.last.send({ lines: spoken(['One.', 'Two.']) })
    stored = liveSession({ lines: spoken(['One.']) }) // an answer that was already on its way
    FakeSocket.last.drop()
    expect(screen.getByText(/Connection lost/)).toBeVisible()
    await waitFor(() => expect(FakeSocket.all).toHaveLength(2), { timeout: 4000 })
    await waitFor(() => expect(screen.queryByText(/Connection lost/)).toBeNull())
    expect(texts()).toEqual(['One.', 'Two.'])
    await FakeSocket.last.send({ lines: spoken(['One.', 'Two.', 'Three.']) })
    expect(texts()).toEqual(['One.', 'Two.', 'Three.'])
  })

  it('says plainly when a session failed, and keeps what was heard', async () => {
    open('/live/LIVE-1', 'officer', {
      liveSession: async () =>
        liveSession({
          state: 'failed',
          error_message: 'The speech model is not downloaded.',
          lines: spoken(['One.']),
          readings: [
            {
              heard_seconds: 4, failed: false,
              engine: 'qwen3:4b',
              note: null,
              summary: null,
              seconds: 1,
              alert_codes: [],
              considered: [],
              unclear: [],
            },
          ],
        }),
    })
    expect(await screen.findByRole('alert')).toHaveTextContent('The speech model is not downloaded.')
    expect(texts()).toEqual(['One.'])
    expect(screen.getByText(/The rest was not checked/)).toBeVisible()
    expect(screen.queryByText('No alert raised')).toBeNull()
    expect(FakeSocket.all).toHaveLength(0)
  })

  it('never calls a conversation clear when the analysis failed', async () => {
    open('/live/LIVE-1', 'officer', {
      liveSession: async () =>
        liveSession({
          state: 'ended',
          end_reason: 'finished',
          lines: spoken(['One.']),
          readings: [
            {
              heard_seconds: 5,
              failed: true,
              engine: 'qwen3:4b',
              note: 'Ollama is not running on this computer.',
              summary: null,
              seconds: 0,
              alert_codes: [],
              considered: [],
              unclear: [],
            },
          ],
        }),
    })
    expect(await screen.findByText('The AI analysis failed')).toBeVisible()
    expect(screen.getByText(/does not mean the conversation is safe/)).toBeVisible()
    expect(screen.queryByText('No alert raised')).toBeNull()
  })

  it('never presents the development rules as AI', async () => {
    open('/live/LIVE-1', 'officer', {
      liveSession: async () =>
        liveSession({
          lines: spoken(['One.']),
          readings: [
            {
              heard_seconds: 5, failed: false,
              engine: 'development-rules',
              note: 'The development rules read English only.',
              summary: null,
              seconds: 0,
              alert_codes: [],
              considered: [],
              unclear: [],
            },
          ],
        }),
    })
    expect(await screen.findByText('Development rules, not AI')).toBeVisible()
    expect(screen.getByText(/read English only/)).toBeVisible()
    expect(screen.getByText(/Fixed patterns made this result, not AI/)).toBeVisible()
  })
})
