import { Select } from '@/components/ui/select'
import { SEPARATOR, useTelephones } from '@/features/telephones/places'
import type { PlaceFilters } from '@/lib/api'

const ANY = 'all'

export function PlaceFilter({
  value,
  update,
  only,
}: {
  value: PlaceFilters
  update: (changes: { telephone?: string; area?: string }) => void
  only?: 'telephone' | 'area'
}) {
  const { data } = useTelephones()
  const { telephone, prison, block } = value
  const area = prison && block ? prison + SEPARATOR + block : undefined
  const phones = (data?.items ?? []).filter(
    (item) => item.code === telephone || !area || (item.prison === prison && item.block === block),
  )
  // What the address asks for stays visible, also when it is not in the list.
  const codes = phones.map((item) => item.code)
  if (telephone && !codes.includes(telephone)) codes.unshift(telephone)
  const areas = (data?.areas ?? []).map((item) => item.prison + SEPARATOR + item.block)
  if (area && !areas.includes(area)) areas.unshift(area)
  const names = new Map(phones.map((item) => [item.code, item.name]))
  return (
    <>
      {only !== 'telephone' && (
        <Select
          label="Block"
          value={area ?? ANY}
          options={[
            { value: ANY, label: 'All blocks' },
            ...areas.map((name) => ({ value: name, label: name })),
          ]}
          onValueChange={(next) =>
            update({ area: next === ANY ? undefined : next, telephone: undefined })
          }
          className="max-w-64 min-w-34"
        />
      )}
      {only !== 'area' && (
        <Select
          label="Telephone"
          value={telephone ?? ANY}
          options={[
            { value: ANY, label: 'All telephones' },
            ...codes.map((code) => ({
              value: code,
              label: names.has(code) ? `${code}, ${names.get(code)}` : code,
            })),
          ]}
          onValueChange={(next) => update({ telephone: next === ANY ? undefined : next })}
          className="max-w-64 min-w-38"
        />
      )}
    </>
  )
}
