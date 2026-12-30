import { useQuery } from '@tanstack/react-query'
import { api, type PlaceFilters } from '@/lib/api'

export const SEPARATOR = ' / '

/** `area` in the address is "<prison> / <block>", because two prisons can both have a Block A. */
export function placeFrom(search: URLSearchParams): PlaceFilters {
  const [prison, block] = search.get('area')?.split(SEPARATOR) ?? []
  return {
    telephone: search.get('telephone') || undefined,
    prison: block ? prison : undefined,
    block: block || undefined,
  }
}

export const useTelephones = () =>
  useQuery({ queryKey: ['telephones', {}], queryFn: () => api.telephones() })
