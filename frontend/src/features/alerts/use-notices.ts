import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'
import { api } from '@/lib/api'

const KEY = ['notices']

export function useNotices() {
  return useQuery({
    queryKey: KEY,
    queryFn: api.notices,
    refetchInterval: 3000,
    // The sound matters most when the officer is looking at another window.
    refetchIntervalInBackground: true,
  })
}

/** Records that this user has seen alerts, and puts the new count on every badge at once. */
export function useMarkRead() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: api.markRead,
    onSuccess: async (notices) => {
      // An answer that is still on its way was counted before this and would bring the old number.
      await client.cancelQueries({ queryKey: KEY })
      client.setQueryData(KEY, notices)
    },
  })
}

const subscribe = (changed: () => void) => {
  document.addEventListener('visibilitychange', changed)
  return () => document.removeEventListener('visibilitychange', changed)
}

/** False while the page is in a background tab, where nobody can have seen anything. */
export const usePageVisible = () => useSyncExternalStore(subscribe, () => !document.hidden)
