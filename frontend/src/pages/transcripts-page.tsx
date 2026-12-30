import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useCallback } from 'react'
import { SearchBox } from '@/components/search-box'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { useCan } from '@/features/auth/use-auth'
import { RecordingsTable } from '@/features/recordings/recordings-table'
import { PlaceFilter } from '@/features/telephones/place-filter'
import { placeFrom } from '@/features/telephones/places'
import { api } from '@/lib/api'
import { today } from '@/lib/format'
import { CATEGORY_LABEL, languageLabel } from '@/lib/labels'
import { CATEGORIES } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

const LANGUAGES = ['kn', 'en', 'hi'] as const
const LANGUAGE_OPTIONS = [
  { value: 'all', label: 'All languages' },
  ...LANGUAGES.map((code) => ({ value: code, label: languageLabel(code) })),
] as const
const RESULT_OPTIONS = [
  { value: 'all', label: 'Any result' },
  { value: 'alert', label: 'Alert raised' },
  { value: 'clear', label: 'No alert raised' },
] as const

const CATEGORY_OPTIONS = [
  { value: 'all', label: 'Any category' },
  ...CATEGORIES.map((value) => ({ value, label: CATEGORY_LABEL[value] })),
] as const
const DATE = /^\d{4}-\d{2}-\d{2}$/

export default function TranscriptsPage() {
  const [search, update] = useUrlParams()
  const analyses = useCan()('analysis.run')
  const q = search.get('q') ?? ''
  const language = oneOf(search.get('language'), LANGUAGES)
  const result = oneOf(search.get('result'), ['alert', 'clear'])
  const category = oneOf(search.get('category'), CATEGORIES)
  const facility = search.get('facility') ?? undefined
  const place = placeFrom(search)
  const [start, end] = ['start', 'end'].map((key) => {
    const value = search.get(key)
    return value && DATE.test(value) ? value : undefined
  })
  const facilities = useQuery({ queryKey: ['facilities'], queryFn: api.facilities })
  const onSearch = useCallback((value: string) => update({ q: value }), [update])
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">
          {analyses ? 'Transcript Search' : 'Transcripts'}
        </h1>
        <p className="text-muted-foreground">
          Search what was said, then open a conversation to read it beside its audio.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Select
          label="Facility"
          value={facility ?? 'all'}
          options={[
            { value: 'all', label: 'All facilities' },
            ...(facilities.data ?? []).map((item) => ({ value: item.code, label: item.name })),
          ]}
          onValueChange={(value) => update({ facility: value === 'all' ? undefined : value })}
          className="max-w-64 min-w-38"
        />
        <PlaceFilter only="telephone" value={place} update={update} />
        <Select
          label="Category"
          value={category ?? 'all'}
          options={CATEGORY_OPTIONS}
          onValueChange={(value) => update({ category: value === 'all' ? undefined : value })}
          className="w-52"
        />
        <Input
          type="date"
          aria-label="First day"
          value={start ?? ''}
          max={end ?? today()}
          onChange={(event) => update({ start: event.target.value || undefined })}
          className="w-38"
        />
        <span className="text-muted-foreground">to</span>
        <Input
          type="date"
          aria-label="Last day"
          value={end ?? ''}
          min={start}
          max={today()}
          onChange={(event) => update({ end: event.target.value || undefined })}
          className="w-38"
        />
        {(facility || place.telephone || category || start || end) && (
          <Button
            variant="ghost"
            className="text-muted-foreground"
            onClick={() =>
              update({ facility: undefined, telephone: undefined, category: undefined, start: undefined, end: undefined })
            }
          >
            <X /> Clear filters
          </Button>
        )}
      </div>
      <RecordingsTable
        title="Conversations"
        query={{
          q: q || undefined,
          status: 'completed',
          facility,
          telephone: place.telephone,
          category,
          start,
          end,
          language,
          flagged: result && result === 'alert',
          page: pageFrom(search),
          page_size: 12,
        }}
        onPage={(page) => update({ page: String(page) })}
        empty="No transcript matches this search."
        action={
          <div className="flex flex-wrap gap-2">
            <SearchBox
              value={q}
              onChange={onSearch}
              label="Search transcripts"
              placeholder="Search words, title or ID"
              className="w-72"
            />
            <Select
              label="Language"
              value={language ?? 'all'}
              options={LANGUAGE_OPTIONS}
              onValueChange={(value) => update({ language: value === 'all' ? undefined : value })}
              className="w-38"
            />
            <Select
              label="Result"
              value={result ?? 'all'}
              options={RESULT_OPTIONS}
              onValueChange={(value) => update({ result: value === 'all' ? undefined : value })}
              className="w-38"
            />
          </div>
        }
      />
    </div>
  )
}
