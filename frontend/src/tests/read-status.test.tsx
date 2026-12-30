import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { Notices } from '@/lib/types'
import { alertDetail, alertRow, open, type RoleName, telephones } from './helpers'

const CODES = ['ALT-3', 'ALT-2', 'ALT-1'] // newest first, two on a page

/** A small server for one user: it remembers what was read, and nothing else can change. */
function server(role: RoleName, path: string) {
  const unread = new Set(CODES)
  const notices = (): Notices => ({
    unread: unread.size,
    newest: unread.size ? '2026-12-30T10:00:00.123456Z' : null,
    urgent: [],
  })
  const markRead = vi.fn(async (what: { codes: string[] } | { raised_until: string }) => {
    for (const code of 'codes' in what ? what.codes : CODES) unread.delete(code)
    return notices()
  })
  const user = open(path, role, {
    notices: async () => notices(),
    markRead,
    telephones: () => telephones(),
    alert: async (code) => alertDetail({ code }),
    alerts: async () => ({
      items: CODES.slice(0, 2).map((code) => alertRow({ code, unread: unread.has(code) })),
      total: 3,
      status_counts: { pending: 3, acknowledged: 0, escalated: 0, resolved: 0 },
      page: 1,
      page_size: 2,
    }),
  })
  return { user, markRead, unread }
}

const badge = () =>
  screen.getAllByRole('link', { name: /^Alert Center/ }).map((link) => link.textContent)[0]
const hidden = (value: boolean) => {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(value)
  document.dispatchEvent(new Event('visibilitychange'))
}
afterEach(() => vi.restoreAllMocks())

it('lowers the badge by the alerts on the screen, without a refresh and without reviewing', async () => {
  const { markRead, unread } = server('officer', '/alerts')
  await waitFor(() => expect(badge()).toBe('Alert Center1 unread'))
  expect(markRead).toHaveBeenCalledExactlyOnceWith({ codes: ['ALT-3', 'ALT-2'] }, expect.anything())
  expect([...unread]).toEqual(['ALT-1'])
  // The officer still sees which ones were new, and that all of them wait for a review.
  expect(screen.getAllByText('New')).toHaveLength(2)
  expect(within(screen.getByRole('table')).getAllByText('Pending review')).toHaveLength(2)
})

it('marks the rest as read on request, up to the latest one that was counted', async () => {
  const { user, markRead } = server('superintendent', '/alerts')
  await screen.findByText('1 unread alert.')
  await user.click(screen.getByRole('button', { name: 'Mark all as read' }))
  await waitFor(() => expect(badge()).toBe('Alert Center'))
  expect(markRead).toHaveBeenLastCalledWith(
    { raised_until: '2026-12-30T10:00:00.123456Z' },
    expect.anything(),
  )
  expect(screen.queryByRole('button', { name: 'Mark all as read' })).not.toBeInTheDocument()
})

it('marks an alert that is opened directly', async () => {
  const { markRead } = server('officer', '/alerts/ALT-1')
  await waitFor(() => expect(badge()).toBe('Alert Center2 unread'))
  expect(markRead).toHaveBeenCalledExactlyOnceWith({ codes: ['ALT-1'] }, expect.anything())
})

it('waits until the page can be seen', async () => {
  hidden(true)
  const { markRead } = server('officer', '/alerts')
  expect(await screen.findAllByText('New')).toHaveLength(2)
  expect(badge()).toBe('Alert Center3 unread')
  expect(markRead).not.toHaveBeenCalled()
  hidden(false)
  await waitFor(() => expect(badge()).toBe('Alert Center1 unread'))
})

it('keeps the badge when marking fails, and tries again', async () => {
  const { markRead } = server('officer', '/alerts')
  markRead.mockRejectedValueOnce(new Error('offline'))
  await waitFor(() => expect(badge()).toBe('Alert Center3 unread'))
  await waitFor(() => expect(badge()).toBe('Alert Center1 unread'), { timeout: 8000 })
  expect(markRead).toHaveBeenCalledTimes(2)
}, 15_000)

it('never marks anything for an analyst', async () => {
  const { markRead } = server('analyst', '/alerts')
  await screen.findByText('ALT-3')
  expect(markRead).not.toHaveBeenCalled()
  expect(badge()).toBe('Alert Center')
})
