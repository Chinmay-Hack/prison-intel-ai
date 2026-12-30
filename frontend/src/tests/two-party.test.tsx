import { act, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { LiveDetail, LiveLoad, NewTelephone } from '@/lib/types'
import { engine, liveAlert, liveSession, open, spoken, telephone, telephones } from './helpers'

const sockets: { url: string; onmessage?: (m: { data: string }) => void }[] = []
beforeEach(() => {
  sockets.length = 0
  vi.stubGlobal(
    'WebSocket',
    class {
      onmessage?: (m: { data: string }) => void
      url: string
      constructor(url: string) {
        this.url = url
        sockets.push(this)
      }
      close() {}
    },
  )
})

const load: LiveLoad = {
  speech: { waiting: 1, busy: true, longest_wait_seconds: 4.2 },
  analysis: { waiting: 0, busy: false, longest_wait_seconds: 0 },
  recordings_waiting: 0,
  calls: [],
  max_sessions: 3,
  speech_delay_average: 7.25,
  analysis_seconds_average: null,
}
const line = (position: number, speaker: string, text: string, translation: string | null = null) => ({
  ...spoken([text], position)[0],
  speaker,
  translation,
  language: 'kn',
  written_in: ['kn'],
})
const channel = (side: 'prison' | 'visitor', loud: number) => ({
  side,
  attribution: 'source_channel' as const,
  note: null,
  waveform: [loud, loud],
})
const twoSided = (changes: Partial<LiveDetail> = {}) =>
  liveSession({
    state: 'paused',
    languages: ['kn', 'en'],
    channels: [channel('prison', 0.9), channel('visitor', 0)],
    lines: [line(0, 'prison', 'ಹಲೋ ಅಮ್ಮಾ', 'Hello mother'), line(1, 'visitor', 'ಹೇಗಿದ್ದೀಯಾ', 'How are you')],
    ...changes,
  })
const call = (code: string) => ({
  code, name: code, kind: 'prerecorded' as const, phones: [], state: 'running' as const, started_at: '2026-12-29T10:00:00Z', heard_seconds: 5,
  duration_seconds: 40, language: 'kn', alert_count: 0, can_control: true, work: null,
})
const wall = (sessions: Record<string, LiveDetail>, ...phones: ReturnType<typeof telephone>[]) => ({
  engine: async () => engine(),
  liveLoad: async () => load,
  liveSessions: async () => ({ active: [], recent: [] }),
  liveSession: async (code: string) => sessions[code],
  telephones: () => telephones(...phones),
})

describe('a call with two sides', () => {
  it('shows each side apart, with the original words before the English', async () => {
    open('/live', 'officer', wall(
      { 'LIVE-1': twoSided({ state: 'running' }) },
      telephone({ status: 'in_call', call: call('LIVE-1') }),
    ))
    const prison = await screen.findByRole('region', { name: 'SPEAKER A / PRISONER SIDE' })
    const visitor = screen.getByRole('region', { name: 'SPEAKER B / VISITOR SIDE' })
    expect(prison).toHaveTextContent(/ಜೈಲಿನ ಕಡೆ.*Sound now.*ಹಲೋ ಅಮ್ಮಾ.*Hello mother/)
    expect(visitor).toHaveTextContent(/Silent.*ಹೇಗಿದ್ದೀಯಾ.*How are you/)
    expect(prison).not.toHaveTextContent('ಹೇಗಿದ್ದೀಯಾ')
    expect(screen.getByText('Kannada + English')).toBeVisible()
  })

  it('keeps two calls apart, each on its own connection', async () => {
    open('/live', 'officer', wall(
      {
        'LIVE-1': twoSided(),
        'LIVE-2': twoSided({ code: 'LIVE-2', lines: [], alerts: [liveAlert()] }),
      },
      telephone({ status: 'in_call', call: call('LIVE-1') }),
      telephone({ code: 'PHONE-002', status: 'in_call', call: call('LIVE-2') }),
    ))
    const first = await screen.findByRole('listitem', { name: 'PHONE-001' })
    const second = screen.getByRole('listitem', { name: 'PHONE-002' })
    const flags = await within(second).findByRole('list', { name: 'Flags' })
    expect(flags).toHaveTextContent(/Planned violence.*Critical.*Speaker A, prisoner side.*00:08.*Not verified/)
    expect(within(first).queryByRole('list', { name: 'Flags' })).toBeNull()
    expect(sockets.map((s) => s.url.match(/LIVE-\d/)![0]).sort()).toEqual(['LIVE-1', 'LIVE-2'])

    const socket = sockets.find((s) => s.url.includes('LIVE-2'))!
    await act(async () => {
      socket.onmessage!({
        data: JSON.stringify(twoSided({ code: 'LIVE-2', lines: [line(0, 'visitor', 'ಹೊಸ ಮಾತು')] })),
      })
      await new Promise((resolve) => setTimeout(resolve))
    })
    expect(second).toHaveTextContent('ಹೊಸ ಮಾತು')
    expect(first).not.toHaveTextContent('ಹೊಸ ಮಾತು')
  })

  it('never says who the inmate is on a mixed channel', async () => {
    open('/live/LIVE-1', 'officer', {
      liveSession: async () =>
        twoSided({
          channels: [{ side: 'unknown', attribution: 'voice_separation', note: null, waveform: null }],
          lines: [line(0, 'speaker_1', 'ಒಂದು'), line(1, 'unknown', 'ಎರಡು')],
        }),
    })
    expect(await screen.findByRole('region', { name: 'SPEAKER 1' })).toHaveTextContent('ಒಂದು')
    expect(screen.getByText(/1 of 2 lines could not be given to a voice/)).toHaveTextContent(
      'do not say who is the inmate',
    )
    expect(screen.queryByText(/PRISONER SIDE/)).toBeNull()
  })
})

describe('the wall of telephones', () => {
  it('filters by facility, call status and words', async () => {
    const phones = [
      telephone({ status: 'in_call', call: { ...call('LIVE-1'), alert_count: 1 } }),
      telephone({ code: 'PHONE-002', prison: 'Demo South' }),
      telephone({ code: 'PHONE-003', prison: 'Demo South', name: 'Library' }),
    ]
    const names = () => screen.queryAllByRole('listitem', { name: /^PHONE/ }).map((i) => i.getAttribute('aria-label'))
    open('/live?facility=Demo+South&q=lib', 'officer', wall({ 'LIVE-1': twoSided() }, ...phones))
    await screen.findByRole('listitem', { name: 'PHONE-003' })
    expect(names()).toEqual(['PHONE-003'])
  })

  it('shows only calls with an alert when asked', async () => {
    open('/live?call=flagged', 'officer', wall(
      { 'LIVE-1': twoSided() },
      telephone({ code: 'PHONE-002' }),
      telephone({ status: 'in_call', call: { ...call('LIVE-1'), alert_count: 1 } }),
    ))
    await screen.findByRole('listitem', { name: 'PHONE-001' })
    expect(screen.queryByRole('listitem', { name: 'PHONE-002' })).toBeNull()
  })

  it('says what waits, and does not invent what cannot be read', async () => {
    open('/live', 'officer', wall({}, telephone()))
    expect(await screen.findByText('1 call waiting, longest 4 s')).toBeVisible()
    expect(screen.getByText('No data yet')).toBeVisible()
    expect(screen.queryByText(/memory/i)).toBeNull()
  })
})

it('a telephone without an ID gets one from the server', async () => {
  const addTelephones = vi.fn<(items: NewTelephone[]) => Promise<never[]>>(async () => [])
  const user = open('/telephones', 'admin', {
    telephones: () => telephones(telephone()),
    facilities: async () => [
      { code: 'FAC-001', name: 'Demo North', place: '', is_demo: true, telephones: 1, active_calls: 0 },
    ],
    addTelephones,
  })
  expect(await screen.findByText('FAC-001')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Add telephones' }))
  await user.type(screen.getByLabelText('Block or section'), 'Block D')
  await user.type(screen.getByLabelText('Number of telephone 1'), 'D-1')
  await user.type(screen.getByLabelText('Authorization reference'), 'DEMO')
  await user.click(screen.getByRole('button', { name: 'Add 1 telephone' }))
  expect(addTelephones.mock.calls[0][0][0]).toMatchObject({
    code: null, audio_source: 'simulated', channel_layout: 'prison_first',
  })
})
