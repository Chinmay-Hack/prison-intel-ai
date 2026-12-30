import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { LiveDetail, LiveUpdate } from '@/lib/types'

const RETRY_MS = 1500
/** What a new alert or the end of a session changes elsewhere in the app. */
const AFFECTED = ['alerts', 'overview', 'activity', 'recordings', 'intelligence', 'live-sessions', 'engine', 'telephones', 'telephone']

export type LiveSession = LiveDetail & {
  /** When this arrived, so the clock can run on between two messages. */
  received_at: number
}

export const isOver = (session: { state: LiveDetail['state'] }) =>
  session.state === 'ended' || session.state === 'failed'

/** Stored lines never change or disappear, so an older answer that arrives late removes none. */
function withDetail(known: LiveSession | undefined, detail: LiveDetail): LiveSession {
  const lines = known && known.lines.length > detail.lines.length ? known.lines : detail.lines
  return { ...detail, lines, received_at: Date.now() }
}

function withUpdate(known: LiveSession, update: LiveUpdate): LiveSession {
  const lines = update.lines.length
    ? [...known.lines.slice(0, update.lines_from), ...update.lines]
    : known.lines
  return { ...known, ...update, lines, received_at: Date.now() }
}

/** Loads a session once, then follows it over a WebSocket until it ends. */
export function useLiveSession(code: string) {
  const client = useQueryClient()
  const [connected, setConnected] = useState(false)
  const { data, error, refetch } = useQuery({
    queryKey: ['live', code],
    queryFn: async () =>
      withDetail(client.getQueryData<LiveSession>(['live', code]), await api.liveSession(code)),
    refetchOnMount: 'always',
    refetchOnWindowFocus: false,
  })

  const following = data !== undefined && !isOver(data)
  useEffect(() => {
    if (!following) return
    let socket: WebSocket
    let timer: ReturnType<typeof setTimeout>
    let left = false
    const connect = () => {
      socket = new WebSocket(api.liveStreamUrl(code))
      socket.onopen = () => setConnected(true)
      socket.onmessage = (message) => {
        const update: LiveUpdate = JSON.parse(message.data)
        client.setQueryData<LiveSession>(['live', code], (known) => known && withUpdate(known, update))
      }
      socket.onclose = () => {
        setConnected(false)
        if (left) return
        timer = setTimeout(() => {
          refetch() // the session may have ended meanwhile, or the sign-in
          connect()
        }, RETRY_MS)
      }
    }
    connect()
    return () => {
      left = true
      clearTimeout(timer)
      socket.close()
    }
  }, [client, code, following, refetch])

  const alertCount = data?.alerts.length
  useEffect(() => {
    client.invalidateQueries({
      predicate: (query) => AFFECTED.includes(String(query.queryKey[0])),
    })
  }, [client, alertCount, following])

  const control = useMutation({
    mutationFn: (step: 'pause' | 'resume' | 'stop') => api.liveStep(code, step),
    onSuccess: (detail) =>
      client.setQueryData<LiveSession>(['live', code], (known) => withDetail(known, detail)),
    onError: () => refetch(),
  })
  return { session: data, error, refetch, lost: following && !connected, control }
}

/** Seconds of audio heard so far, moving between messages like the call itself. */
export function useHeard(session: LiveSession): number {
  const { state, heard_seconds, received_at } = session
  // Nobody knows how long a call between two phones will be, so its clock runs on freely.
  const duration_seconds =
    session.kind === 'two_phones' && state === 'running' ? Infinity : session.duration_seconds
  const running = state === 'running'
  const read = useCallback(() => {
    const heard = heard_seconds ?? 0
    const passed = running ? Math.max(0, Date.now() - received_at) / 1000 : 0
    return Math.min(duration_seconds ?? 0, heard + passed)
  }, [running, heard_seconds, duration_seconds, received_at])
  const [, redraw] = useState(0)
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => redraw((count) => count + 1), 200)
    return () => clearInterval(timer)
  }, [running])
  return read()
}
