import { useMemo } from 'react'
import { placeFrom } from '@/features/telephones/places'
import type { AlertFilters, AlertQuery } from '@/lib/api'
import { addDays, today } from '@/lib/format'
import {
  ALERT_STATUSES,
  type AlertStatus,
  CATEGORIES,
  type Category,
  PRIORITIES,
  type Priority,
} from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

export const RANGE_PRESETS = ['7', '30', '90', 'custom'] as const
export type RangePreset = (typeof RANGE_PRESETS)[number]
export const SORTS = ['newest', 'oldest', 'priority'] as const
export type Sort = (typeof SORTS)[number]
export const PAGE_SIZE = 8

const DATE = /^\d{4}-\d{2}-\d{2}$/

export interface DashboardParams {
  range: RangePreset
  start: string
  end: string
  category?: Category
  priority?: Priority
  status?: AlertStatus
  q: string
  sort: Sort
  page: number
  telephone?: string
  /** Prison and block, as the address holds them. */
  area?: string
  /** Alert open in the side panel. */
  alert?: string
}

export function useDashboardParams() {
  const [search, setSearch] = useUrlParams('alert')
  const update: UpdateParams = setSearch

  const params = useMemo<DashboardParams>(() => {
    const range = oneOf(search.get('range'), RANGE_PRESETS) ?? '30'
    const now = today()
    const date = (key: string, fallback: string) => {
      const value = search.get(key)
      return value && DATE.test(value) && !Number.isNaN(Date.parse(value)) ? value : fallback
    }
    const isCustom = range === 'custom'
    return {
      range,
      start: isCustom ? date('start', addDays(now, -29)) : addDays(now, 1 - Number(range)),
      end: isCustom ? date('end', now) : now,
      category: oneOf(search.get('category'), CATEGORIES),
      priority: oneOf(search.get('priority'), PRIORITIES),
      status: oneOf(search.get('status'), ALERT_STATUSES),
      q: search.get('q') ?? '',
      sort: oneOf(search.get('sort'), SORTS) ?? 'newest',
      page: pageFrom(search),
      telephone: search.get('telephone') ?? undefined,
      area: search.get('area') ?? undefined,
      alert: search.get('alert') ?? undefined,
    }
  }, [search])

  const filters: AlertFilters = {
    start: params.start,
    end: params.end,
    category: params.category,
    priority: params.priority,
    ...placeFrom(search),
  }
  const query: AlertQuery & { page_size: number } = {
    ...filters,
    status: params.status,
    q: params.q || undefined,
    sort: params.sort,
    page: params.page,
    page_size: PAGE_SIZE,
  }
  return { params, filters, query, update }
}

export type UpdateParams = (
  changes: Partial<Record<keyof DashboardParams, string | undefined>>,
) => void
