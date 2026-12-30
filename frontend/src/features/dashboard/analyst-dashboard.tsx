import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ChartColumn, Search } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { RecurringTable } from '@/features/analysis/recurring-table'
import { CategoryCard } from '@/features/dashboard/category-card'
import { FilterBar } from '@/features/dashboard/filter-bar'
import { ProcessingCard } from '@/features/dashboard/processing-card'
import { TrendCard } from '@/features/dashboard/trend-card'
import { useDashboardParams } from '@/features/dashboard/use-dashboard-params'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { Figures, PageTitle } from './figures'

/** Past conversations: searching them, and what they show over time. */
export function AnalystDashboard() {
  const { params, filters, update } = useDashboardParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['role-dashboard', 'analyst'],
    queryFn: api.analystDashboard,
  })
  const overview = useQuery({
    queryKey: ['overview', filters],
    queryFn: () => api.overview(filters),
    placeholderData: keepPreviousData,
  })
  const patterns = useQuery({
    queryKey: ['patterns', filters],
    queryFn: () => api.patterns(filters),
    placeholderData: keepPreviousData,
  })
  return (
    <div className="space-y-5">
      <PageTitle
        title="Analysis Overview"
        action={
          <Button asChild variant="outline">
            <Link to="/reports">
              <ChartColumn /> Reports
            </Link>
          </Button>
        }
      >
        Search past conversations and study what keeps coming back.
      </PageTitle>
      <TranscriptSearch />
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : (
        <Figures
          label="What there is to study"
          items={
            data && [
              {
                label: 'Conversations',
                value: data.conversations,
                hint: data.first && `Since ${formatDateTime(data.first)}`,
                to: '/transcripts',
              },
              { label: 'With audio', value: data.with_audio },
              { label: 'With an alert', value: data.flagged, to: '/transcripts?result=alert' },
              { label: 'Hours of audio', value: data.audio_hours },
              {
                label: 'Your findings',
                value: data.findings,
                hint: `${data.findings_waiting} not answered yet`,
                to: '/findings',
              },
            ]
          }
        />
      )}
      <FilterBar params={params} place={filters} update={update} />
      <div className="grid gap-5 xl:grid-cols-[1fr_380px]">
        <TrendCard data={overview.data} />
        <CategoryCard
          categories={overview.data?.categories}
          selected={params.category}
          onSelect={(category) => update({ category })}
        />
      </div>
      <Card>
        <CardHeader
          title="Recurring patterns"
          description="The same category in more than one conversation of a telephone. It says where to look, not who."
          action={
            <Link to="/patterns" className="text-[13px] text-primary hover:underline">
              All patterns and comparisons
            </Link>
          }
        />
        {patterns.error && !patterns.data ? (
          <ErrorState error={patterns.error} onRetry={() => patterns.refetch()} />
        ) : (
          <RecurringTable rows={patterns.data?.recurring.slice(0, 6)} />
        )}
      </Card>
      <ProcessingCard data={overview.data} />
    </div>
  )
}

function TranscriptSearch() {
  const [text, setText] = useState('')
  const navigate = useNavigate()
  return (
    <Card className="p-5">
      <form
        role="search"
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          navigate(`/transcripts?q=${encodeURIComponent(text.trim())}`)
        }}
      >
        <label className="min-w-60 grow">
          <span className="mb-1.5 block font-medium">Search what was said</span>
          <Input
            type="search"
            value={text}
            onChange={(event) => setText(event.target.value)}
            placeholder="Words in Kannada, Hindi or English, a title or an ID"
          />
        </label>
        <Button type="submit" disabled={!text.trim()}>
          <Search /> Search transcripts
        </Button>
      </form>
    </Card>
  )
}
