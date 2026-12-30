import { hashKey, type QueryKey, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'

const LISTS = ['role-dashboard', 'users', 'findings', 'finding', 'patterns', 'alert', 'alerts', 'overview', 'activity', 'incident', 'incidents', 'officers', 'audit', 'telephones', 'telephone', 'facilities', 'live-sessions']
const ON_NEXT_VISIT = ['recording', 'recordings', 'intelligence']

/**
 * Saves an officer's step. The answer replaces the record on screen, and everything that lists
 * or counts it is loaded again. A refused step also reloads: someone else may have been faster.
 */
export function useSave() {
  const client = useQueryClient()
  return useCallback(
    async <T>(change: Promise<T>, key?: QueryKey): Promise<T> => {
      let fresh: string | undefined
      try {
        const record = await change
        if (key) {
          client.setQueryData(key, record)
          fresh = hashKey(key)
        }
        return record
      } finally {
        client.invalidateQueries({
          predicate: (query) =>
            LISTS.includes(String(query.queryKey[0])) && query.queryHash !== fresh,
        })
        client.invalidateQueries({
          predicate: (query) => ON_NEXT_VISIT.includes(String(query.queryKey[0])),
          refetchType: 'none',
        })
      }
    },
    [client],
  )
}
