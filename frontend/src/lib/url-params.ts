import { useCallback } from 'react'
import { useSearchParams } from 'react-router'

export type Changes = Record<string, string | undefined>

export function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((item) => item === value)
}

export const pageFrom = (search: URLSearchParams) =>
  Math.max(1, Math.floor(Number(search.get('page'))) || 1)

/**
 * Filters live in the URL, so a filtered view survives a refresh and can be shared.
 * Changing any filter returns to page 1, except the ones named in `keepsPage`.
 */
export function useUrlParams(...keepsPage: string[]) {
  const [search, setSearch] = useSearchParams()
  const exempt = ['page', ...keepsPage].join()
  const update = useCallback(
    (changes: Changes) =>
      setSearch(
        (current) => {
          const next = new URLSearchParams(current)
          for (const [key, value] of Object.entries(changes)) {
            if (value) next.set(key, value)
            else next.delete(key)
          }
          if (!exempt.split(',').some((key) => key in changes)) next.delete('page')
          return next
        },
        { replace: true, preventScrollReset: true },
      ),
    [setSearch, exempt],
  )
  return [search, update] as const
}
