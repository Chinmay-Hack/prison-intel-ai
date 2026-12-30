import { screen, waitFor, within } from '@testing-library/react'
import { useImperativeHandle } from 'react'
import { describe, expect, it, vi } from 'vitest'
import type { PlayerHandle } from '@/features/transcript/player'
import { api } from '@/lib/api'
import type { AlertDetail, Assessment } from '@/lib/types'
import { alertDetail, open, recording, refusal } from './helpers'

const sound = vi.hoisted(() => ({ seek: vi.fn(), playRange: vi.fn() }))
vi.mock('@/features/transcript/player', () => ({
  Player: function Player({ ref }: { ref: React.Ref<PlayerHandle> }) {
    useImperativeHandle(ref, () => sound)
    return <div>Waveform</div>
  },
}))

const REVIEWED: Partial<AlertDetail> = {
  status: 'acknowledged',
  acknowledged: { by: 'Kavya Hegde', at: '2026-12-29T10:05:00Z' },
  verdict: 'not_confirmed',
  officer_findings: [
    {
      id: 1,
      officer: 'Kavya Hegde',
      officer_role: 'Officer',
      verdict: 'not_confirmed',
      note: 'They were talking about a card game.',
      created_at: '2026-12-29T10:06:00Z',
      is_current: true,
    },
  ],
  allowed_steps: ['assign', 'remark', 'review', 'escalate', 'resolve'],
}
const card = (heading: string) =>
  screen.getByRole('heading', { name: heading }).closest('section') as HTMLElement

function review(changes: Partial<AlertDetail> = {}, replies: Partial<typeof api> = {}) {
  return open('/alerts/ALT-1', 'officer', {
    alert: async () => alertDetail(changes),
    recording: async () => recording(),
    ...replies,
  })
}

describe('evidence', () => {
  it('shows the passage with speaker, time and context, and plays exactly that part', async () => {
    const user = review()
    const lines = within(await screen.findByRole('list', { name: 'Transcript excerpt' }))
    const evidence = lines.getByText('You will regret it.').closest('li')!
    expect(evidence).toHaveTextContent('00:08')
    expect(evidence).toHaveTextContent('Speaker 1')
    expect(evidence).toHaveTextContent('Cited as evidence')
    expect(lines.getAllByRole('listitem')).toHaveLength(5) // two lines either side
    await user.click(screen.getByRole('button', { name: /Play evidence/ }))
    expect(sound.playRange).toHaveBeenCalledWith(8, 11)
  })

  it('says so when speakers are unknown or there is no audio', async () => {
    const lines = recording().lines.map((line) => ({ ...line, speaker: null }))
    review({}, { recording: async () => recording({ lines, has_audio: false, waveform: null }) })
    expect(await screen.findByText(/Speaker: Unknown/)).toBeVisible()
    expect(screen.getByText(/no audio file/)).toBeVisible()
    expect(screen.queryByRole('button', { name: /Play evidence/ })).not.toBeInTheDocument()
  })

  it('keeps the AI observation apart from the officer finding', async () => {
    review(REVIEWED)
    await screen.findByRole('heading', { name: 'AI Observation' })
    const ai = card('AI Observation')
    const officer = card('Officer finding')
    expect(ai).toHaveTextContent('NOT VERIFIED')
    expect(ai).toHaveTextContent('A direct threat with a stated time.')
    expect(ai).not.toHaveTextContent('card game')
    expect(officer).toHaveTextContent('NOT SUBSTANTIATED')
    expect(officer).toHaveTextContent('Concern not confirmed')
    expect(officer).toHaveTextContent('They were talking about a card game.')
    expect(officer).not.toHaveTextContent('direct threat')
  })

  it('explains where an observation came from without one combined score', async () => {
    review()
    const ai = (await screen.findByRole('heading', { name: 'AI Observation' })).closest('section, div.rounded-lg, [class*=border-dashed]')!
    expect(ai).toHaveTextContent('0.80 of 1. Not a probability')
    expect(ai).toHaveTextContent('Only the part heard so far was read')
    expect(ai).toHaveTextContent('Clear, word certainty 0.93 of 1')
    expect(ai).toHaveTextContent('Local AI model qwen3:4b, instructions local-1')
  })

  it('does not call the development rules AI', async () => {
    review({
      analysis_engine: 'development-rules',
      provenance: { ...alertDetail().provenance, engine: 'development-rules', is_ai: false },
    })
    expect(await screen.findByRole('heading', { name: 'Automatic observation' })).toBeVisible()
    expect(screen.queryByText('AI Observation')).not.toBeInTheDocument()
  })
})

describe('indirect talk', () => {
  it('says why the wording was noticed and how the assessment changed', async () => {
    const step: Omit<Assessment, 'outcome' | 'heard_seconds' | 'explanation'> = { category: 'prohibited_activity', engine: 'qwen3:4b', prompt_version: 'local-13',
      created_at: '2026-12-29T10:00:00Z', lines: [1], priority: null, signs: [] }
    review({
      review_status: 'requires_review',
      signs: ['contradiction'],
      assessments: [
        { ...step, signs: [], outcome: 'unclear', heard_seconds: 8, explanation: 'It may be a real parcel.' },
        { ...step, lines: [1, 3], signs: ['contradiction'], priority: 'high', outcome: 'concern',
          heard_seconds: 20, explanation: 'The price does not fit.' },
        { ...step, lines: [], signs: [], category: null, outcome: 'not_mentioned', heard_seconds: 32, explanation: null },
      ],
    })
    expect(await screen.findByText('Requires officer review')).toBeVisible()
    expect(card('AI Observation')).toHaveTextContent('Does not fit what was said earlier in the call')
    const steps = within(card('How the assessment changed')).getAllByRole('listitem')
      .map((item) => item.textContent).filter((text) => text?.includes('of the call,'))
    expect(steps).toHaveLength(3)
    expect(steps[0]).toContain('Noticed, but not enough evidence')
    expect(steps[1]).toContain('After 00:20 of the call')
    expect(steps[2]).toContain('No longer mentioned')
  })

  it('compares earlier calls only when asked, and links nobody', async () => {
    const earlierCalls = vi.fn(async () => ({
      telephone: alertDetail().telephone, calls_compared: 4,
      echoes: [{ recording_code: 'REC-7', recorded_at: '2026-12-20T10:00:00Z', words: ['mangoes', 'basket'],
        lines: [recording().lines[0]], alert_codes: [] }],
    }))
    const user = review({}, { earlierCalls })
    await user.click(await screen.findByRole('button', { name: 'Compare' }))
    expect(await screen.findByRole('link', { name: 'REC-7' })).toHaveAttribute('href', '/transcripts/REC-7')
    expect(earlierCalls).toHaveBeenCalledTimes(1)
    expect(screen.getByText(/do not mean the same people/)).toBeVisible()
  })
})

describe('steps', () => {
  it('offers only what the server allows', async () => {
    review()
    expect(await screen.findByRole('button', { name: 'Acknowledge' })).toBeEnabled()
    for (const name of ['Record finding', 'Resolve', 'Reopen', 'Assign an officer'])
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  })

  it('shows who acknowledged the alert as soon as it is saved', async () => {
    const acknowledgeAlert = vi.fn(async () =>
      alertDetail({ ...REVIEWED, verdict: null, officer_findings: [] }),
    )
    const user = review({}, { acknowledgeAlert })
    await user.click(await screen.findByRole('button', { name: 'Acknowledge' }))
    expect(acknowledgeAlert).toHaveBeenCalledWith('ALT-1')
    expect(await screen.findByText(/^Kavya Hegde, 29 Dec/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Acknowledge' })).not.toBeInTheDocument()
    expect(screen.getByText('Needs an officer finding first')).toBeVisible()
  })

  it('needs both a conclusion and a note for a finding', async () => {
    const recordFinding = vi.fn(async () => alertDetail(REVIEWED))
    const user = review(
      { ...REVIEWED, verdict: null, officer_findings: [] },
      { recordFinding },
    )
    await user.click(await screen.findByRole('button', { name: 'Record finding' }))
    const window = within(screen.getByRole('dialog'))
    const submit = window.getByRole('button', { name: 'Record finding' })
    await user.type(window.getByRole('textbox'), '  Card game talk  ')
    expect(submit).toBeDisabled()
    await user.click(window.getByRole('radio', { name: /Concern not confirmed/ }))
    await user.click(submit)
    expect(recordFinding).toHaveBeenCalledWith('ALT-1', 'not_confirmed', 'Card game talk')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it.each([
    ['Resolve', 'Resolve', 'resolveAlert'],
    ['Escalate', 'Escalate', 'escalateAlert'],
  ] as const)('%s is impossible without a written reason', async (button, submit, call) => {
    const reply = vi.fn(async () => alertDetail(REVIEWED))
    const user = review(REVIEWED, { [call]: reply })
    await user.click(await screen.findByRole('button', { name: button }))
    const window = within(screen.getByRole('dialog'))
    expect(window.getByRole('button', { name: submit })).toBeDisabled()
    await user.type(window.getByRole('textbox'), '    a')
    expect(window.getByRole('button', { name: submit })).toBeDisabled()
    await user.type(window.getByRole('textbox'), ' clear reason')
    await user.click(window.getByRole('button', { name: submit }))
    expect(reply).toHaveBeenCalledWith('ALT-1', 'a clear reason')
  })

  it('explains a refusal and keeps what was typed', async () => {
    const user = review(REVIEWED, {
      resolveAlert: async () => {
        throw refusal(409, 'This alert is resolved. Reopen it to make changes.')
      },
    })
    await user.click(await screen.findByRole('button', { name: 'Resolve' }))
    const window = within(screen.getByRole('dialog'))
    await user.type(window.getByRole('textbox'), 'All checked')
    await user.click(window.getByRole('button', { name: 'Resolve' }))
    expect(await window.findByRole('alert')).toHaveTextContent('This alert is resolved.')
    expect(window.getByRole('textbox')).toHaveValue('All checked')
  })

  it('marks a finding from before a reopening as no longer current', async () => {
    review({
      officer_findings: [{ ...REVIEWED.officer_findings![0], is_current: false }],
    })
    await screen.findByRole('heading', { name: 'Officer finding' })
    expect(card('Officer finding')).toHaveTextContent('NOT RECORDED YET')
    expect(card('Officer finding')).toHaveTextContent('No longer current')
  })

  it('adds a remark and clears the box', async () => {
    const remarkOnAlert = vi.fn(async () =>
      alertDetail({
        remarks: [
          { id: 1, author: 'Kavya Hegde', author_role: 'Officer', body: 'Asked the block officer.', created_at: '2026-12-29T10:07:00Z' },
        ],
      }),
    )
    const user = review({}, { remarkOnAlert })
    const box = await screen.findByRole('textbox', { name: 'New remark' })
    await user.type(box, 'Asked the block officer.')
    await user.click(screen.getByRole('button', { name: 'Add remark' }))
    expect(remarkOnAlert).toHaveBeenCalledWith('ALT-1', 'Asked the block officer.')
    expect(await screen.findByText('Asked the block officer.', { selector: 'p' })).toBeVisible()
    expect(box).toHaveValue('')
  })

  it('lets a senior officer assign someone else', async () => {
    const assignAlert = vi.fn(async () =>
      alertDetail({ assigned_officer: { id: 7, full_name: 'Imran Pasha', role_label: 'Officer' } }),
    )
    const user = open('/alerts/ALT-1', 'superintendent', {
      alert: async () => alertDetail(),
      recording: async () => recording(),
      officers: async () => [
        { id: 7, full_name: 'Imran Pasha', role_label: 'Officer', open_alerts: 3, pending_alerts: 1, can_be_assigned: true, open_incidents: 0 },
      ],
      assignAlert,
    })
    await user.click(await screen.findByRole('button', { name: 'Assign an officer' }))
    const window = within(screen.getByRole('dialog'))
    await user.click(await window.findByRole('radio', { name: /Imran Pasha/ }))
    await user.click(window.getByRole('button', { name: 'Assign' }))
    expect(assignAlert).toHaveBeenCalledWith('ALT-1', 7)
    expect(await screen.findByText('Imran Pasha')).toBeVisible()
  })
})
