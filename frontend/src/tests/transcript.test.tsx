import { screen, within } from '@testing-library/react'
import { useImperativeHandle } from 'react'
import { expect, it, vi } from 'vitest'
import type { Mark, PlayerHandle } from '@/features/transcript/player'
import { alertDetail, open, recording } from './helpers'

const sound = vi.hoisted(() => ({ seek: vi.fn(), playRange: vi.fn() }))
vi.mock('@/features/transcript/player', () => ({
  Player: function Player({ ref, marks }: { ref: React.Ref<PlayerHandle>; marks: Mark[] }) {
    useImperativeHandle(ref, () => sound)
    return <div>Shaded: {marks.map((mark) => `${mark.start}-${mark.end}`).join()}</div>
  },
}))

it('still plays lines, marks evidence and leads to the full review', async () => {
  const user = open('/transcripts/REC-1?focus=ALT-1', 'officer', {
    recording: async () => recording(),
    alert: async () => alertDetail(),
  })
  expect(await screen.findByText('Shaded: 8-11')).toBeVisible()
  const lines = within(screen.getByRole('list', { name: '6 lines' }))
  expect(lines.getAllByText('Cited as evidence')).toHaveLength(1)
  await user.click(lines.getByRole('button', { name: /Leave me alone/ }))
  expect(sound.seek).toHaveBeenLastCalledWith(12, true)

  await user.click(screen.getByRole('button', { name: 'ALT-1' }))
  expect(await screen.findByRole('link', { name: 'Review this alert' })).toHaveAttribute(
    'href',
    '/alerts/ALT-1',
  )
})
