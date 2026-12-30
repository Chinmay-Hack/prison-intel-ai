import { screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '@/lib/api'
import type { CallPhone, Joining, JoiningPlace, LiveDetail } from '@/lib/types'
import { engine, liveSession, open, refusal, spoken, telephone, telephones } from './helpers'

beforeEach(() => {
  vi.stubGlobal('WebSocket', class { close() {} })
})

const LABEL = 'REAL-TIME CALL BETWEEN TWO PHONES — NOT A PRISON OR MOBILE LINE'
const phone = (side: 'prison' | 'visitor', changes: Partial<CallPhone> = {}): CallPhone => ({
  side, state: 'waiting', link: 'new', joined_at: null, speaking: false, levels: [],
  interruptions: 0, missing_seconds: 0, ...changes,
})
const call = (changes: Partial<LiveDetail> = {}) =>
  liveSession({
    name: 'Call on PHONE-001', kind: 'two_phones', state: 'waiting', recording_code: null,
    phones: [phone('prison'), phone('visitor')], lines: [], heard_seconds: null,
    duration_seconds: null, ...changes,
  })
const place = (rows: string[] | null, changes: Partial<JoiningPlace> = {}): JoiningPlace => ({
  state: 'waiting', seconds_left: 540, qr: rows ? [rows, ['111', '111', '111']] : [], ...changes,
})
const taken = (state: JoiningPlace['state']) => place(null, { state, seconds_left: null })
const joining = (changes: Partial<Joining> = {}): Joining => ({
  pages: ['https://192.168.1.20:8443'],
  prison: place(['101', '010', '111']),
  visitor: place(['100', '010', '001']),
  prison_link: 'https://localhost:8443/prison#token',
  ...changes,
})
const squares = (area: HTMLElement) =>
  within(area).getByRole('img', { name: /^QR code/ }).querySelector('path')?.getAttribute('d')?.match(/M/g)?.length
const base = {
  engine: async () => engine(),
  liveSessions: async () => ({ active: [], recent: [] }),
  telephones: () => telephones(telephone()),
}

describe('a call between two phones', () => {
  it('starts with one click and shows one QR code for each side, and nothing to type in', async () => {
    const startCall = vi.fn(async () => call())
    const user = open('/live', 'officer', {
      ...base, startCall, liveSession: async () => call(), joining: async () => joining(),
      telephones: () => telephones(telephone({ access_number: '583921' })),
    })
    const card = await screen.findByRole('listitem', { name: 'PHONE-001' })
    expect(card).toHaveTextContent('Available')
    expect(card).not.toHaveTextContent('583921')
    await user.click(screen.getByRole('button', { name: 'Start a call on PHONE-001' }))
    expect(startCall).toHaveBeenCalledWith('PHONE-001')
    const prison = await screen.findByRole('region', { name: 'PRISONER SIDE' })
    const visitor = screen.getByRole('region', { name: 'VISITOR SIDE' })
    expect(prison.compareDocumentPosition(visitor)).toBe(Node.DOCUMENT_POSITION_FOLLOWING) // left, right
    expect(screen.getAllByRole('img', { name: /^QR code/ })).toHaveLength(2)
    expect([squares(prison), squares(visitor)]).toEqual([6, 3])
    expect(prison).toHaveTextContent('Scan with prison-side phone')
    expect(visitor).toHaveTextContent("Scan with visitor's phone")
    for (const side of [prison, visitor]) expect(side).toHaveTextContent('Waiting to join')
    expect(within(prison).getByRole('link', { name: 'Use this computer instead of a phone' }))
      .toHaveAttribute('href', 'https://localhost:8443/prison#token')
    const main = screen.getByRole('main')
    expect(main).not.toHaveTextContent(/583921|access number|joining code/i)
    expect(within(main).queryByRole('textbox')).toBeNull()
    expect(screen.getByText(LABEL)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Cancel call' })).toBeEnabled()
  })

  it('changes both QR codes to another network of the computer', async () => {
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => call(),
      joining: async () => joining({ pages: ['https://192.168.137.1:8443', 'https://192.168.1.20:8443'] }),
    })
    await user.click(await screen.findByRole('button', { name: 'use the other network address' }))
    expect(screen.getByText(/The QR codes use 192\.168\.1\.20/)).toBeVisible()
    for (const name of ['PRISONER SIDE', 'VISITOR SIDE']) expect(squares(screen.getByRole('region', { name }))).toBe(9)
  })

  it('offers a new QR code when the time to join is over', async () => {
    const reopenPlace = vi.fn(async () => joining())
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => call(), joining: async () => joining({ prison: taken('expired') }), reopenPlace,
    })
    const prison = await screen.findByRole('region', { name: 'PRISONER SIDE' })
    expect(within(prison).queryByRole('img', { name: /^QR code/ })).toBeNull()
    await user.click(within(prison).getByRole('button', { name: 'New QR code' }))
    expect(reopenPlace).toHaveBeenCalledWith('LIVE-1', 'prison')
  })

  it('explains why a call cannot start', async () => {
    const user = open('/live', 'officer', {
      ...base, startCall: vi.fn().mockRejectedValue(refusal(409, 'Phones cannot join at the moment.')),
    })
    await user.click(await screen.findByRole('button', { name: 'Start a call on PHONE-001' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Phones cannot join at the moment.')
  })

  it('shows who has joined and asks before a phone is removed', async () => {
    const reopenPlace = vi.fn(async () => joining())
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => call({ phones: [phone('prison'), phone('visitor', { state: 'connected' })] }),
      joining: async () => joining({ visitor: taken('connected') }),
      reopenPlace,
    })
    const visitor = await screen.findByRole('region', { name: 'VISITOR SIDE' })
    expect(visitor).toHaveTextContent('Connected')
    expect(screen.getAllByRole('img', { name: /^QR code/ })).toHaveLength(1)
    expect(screen.getAllByText('Visitor joined, waiting for the prisoner side').length).toBeGreaterThan(0)
    await user.click(within(visitor).getByRole('button', { name: 'Wrong phone?' }))
    expect(reopenPlace).not.toHaveBeenCalled()
    await user.click(within(visitor).getByRole('button', { name: 'Remove this phone' }))
    expect(reopenPlace).toHaveBeenCalledWith('LIVE-1', 'visitor')
  })

  it('shows both sides during the call and ends it', async () => {
    const liveStep = vi.fn(async () => call())
    const both = { state: 'connected' as const, link: 'connected' as const, joined_at: '2026-12-30T10:00:00Z' }
    const user = open('/live/LIVE-1', 'officer', {
      liveSession: async () => call({
        state: 'running', recording_code: 'REC-9', heard_seconds: 12, duration_seconds: 12,
        phones: [phone('prison', { ...both, speaking: true, levels: [0.2, 0.6] }), phone('visitor', { ...both, missing_seconds: 4 })],
        lines: spoken(['Hello mother', 'How are you']).map((line, i) => ({ ...line, speaker: i ? 'visitor' : 'prison' })),
      }),
      liveStep,
    })
    const prison = await screen.findByRole('region', { name: 'SPEAKER A / PRISONER SIDE' })
    const visitor = screen.getByRole('region', { name: 'SPEAKER B / VISITOR SIDE' })
    expect(prison).toHaveTextContent('Hello mother')
    expect(prison).toHaveTextContent('Sound now')
    expect(prison).not.toHaveTextContent('How are you')
    expect(visitor).toHaveTextContent('How are you')
    expect(screen.getByText('The two phones hear each other.')).toBeVisible()
    expect(screen.getByText('4 s of sound missing from Speaker B, visitor side.')).toBeVisible()
    expect(screen.queryByRole('img', { name: /^QR code/ })).toBeNull()
    expect(within(screen.getByRole('region', { name: 'Call' })).getByText('Connected')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Listen' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'End call' }))
    expect(liveStep).toHaveBeenCalledWith('LIVE-1', 'stop')
  })

  it('shows no QR code to an officer who does not control the call', async () => {
    open('/live/LIVE-1', 'officer', { liveSession: async () => call({ can_control: false }) })
    expect(await screen.findByText(/can control this call/)).toBeVisible()
    expect(api.joining).not.toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: 'Cancel call' })).toBeNull()
  })

  it('has a QR code on the page of a live call and nowhere else', () => {
    const files = import.meta.glob<string>('/src/**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true })
    const using = Object.keys(files).filter((name) => !name.includes('/tests/') && /qr-?code|\bqr:/i.test(files[name]))
    expect(using.sort()).toEqual([
      '/src/features/live/join-panel.tsx', '/src/features/live/qr-code.tsx', '/src/lib/types.ts',
    ])
    const panel = Object.keys(files).filter((name) => files[name].includes('/join-panel\''))
    expect(panel).toEqual(['/src/pages/live-session-page.tsx'])
  })
})
