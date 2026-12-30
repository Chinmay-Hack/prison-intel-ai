import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CircleCheck } from 'lucide-react'
import { Link } from 'react-router'
import { PriorityBadge } from '@/components/badges'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Pager } from '@/components/pager'
import { Translation } from '@/components/translation'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { EvaluationCard } from '@/features/analysis/evaluation-card'
import { AiMonitoring } from '@/features/analysis/ai-monitoring'
import { api } from '@/lib/api'
import { formatDateTime, formatDuration } from '@/lib/format'
import { AI_DISCLAIMER, CATEGORY_LABEL, engineLabel, languageLabel } from '@/lib/labels'
import type { AnalyzedConversation, IntelligencePage, Quote } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'
import { cn } from '@/lib/utils'

const PAGE_SIZE = 10
const TABS = [
  { value: undefined, label: 'All' },
  { value: 'flagged', label: 'Alert raised' },
  { value: 'clear', label: 'No alert raised' },
] as const

export default function IntelligenceScreen() {
  const [search, update] = useUrlParams()
  const outcome = oneOf(search.get('outcome'), ['flagged', 'clear'])
  const page = pageFrom(search)
  const { data, error, isPlaceholderData, refetch } = useQuery({
    queryKey: ['intelligence', outcome, page],
    queryFn: () => api.intelligence({ outcome, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">AI Intelligence</h1>
        <p className="text-muted-foreground">
          How each conversation was understood, including the ones that raised no alert.
        </p>
      </div>
      {error ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : !data ? (
        <Skeleton className="h-[32rem]" />
      ) : (
        <>
          <EngineCard data={data} />
          <EvaluationCard />
          <Card>
            <div
              role="group"
              aria-label="Outcome"
              className="flex gap-5 overflow-x-auto overflow-y-hidden border-b px-5 pt-1.5"
            >
              {TABS.map(({ value, label }) => (
                <button
                  key={label}
                  type="button"
                  aria-pressed={outcome === value}
                  onClick={() => update({ outcome: value })}
                  className={cn(
                    'border-b-2 border-transparent py-2 whitespace-nowrap text-muted-foreground hover:text-foreground',
                    outcome === value && 'border-primary font-medium text-foreground',
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            {data.items.length ? (
              <ul className={cn('divide-y transition-opacity', isPlaceholderData && 'opacity-60')}>
                {data.items.map((item) => (
                  <Conversation key={item.recording_code} item={item} />
                ))}
              </ul>
            ) : (
              <EmptyState>
                <p>
                  {data.counts.analyzed
                    ? 'No conversation had this outcome.'
                    : 'Nothing has been analyzed yet. Upload a recording to see how it is read.'}
                </p>
                {!data.counts.analyzed && (
                  <Button asChild>
                    <Link to="/recordings">Upload a recording</Link>
                  </Button>
                )}
              </EmptyState>
            )}
            <Pager
              page={page}
              pages={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPage={(next) => update({ page: String(next) })}
            />
          </Card>
        </>
      )}
    </div>
  )
}

function EngineCard({ data: { counts } }: { data: IntelligencePage }) {
  const figures = [
    ['Analyzed', counts.analyzed],
    ['Alert raised', counts.flagged],
    ['No alert raised', counts.clear],
    ['Strong words, no alert', counts.clear_with_strong_wording],
    ['Analysis failed', counts.failed],
  ] as const
  return (
    <Card className="grid gap-x-10 gap-y-5 p-5 xl:grid-cols-[1fr_auto]">
      <div>
        <AiMonitoring />
        <p className="mt-3 text-[13px] text-muted-foreground">{AI_DISCLAIMER}</p>
      </div>
      <dl className="grid grid-cols-2 content-start gap-x-8 gap-y-3 sm:grid-cols-4 xl:grid-cols-2">
        {figures.map(([label, value]) => (
          <div key={label} className="flex flex-col-reverse">
            <dt className="text-[13px] text-muted-foreground">{label}</dt>
            <dd className="text-xl font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}

function Conversation({ item }: { item: AnalyzedConversation }) {
  const flagged = item.findings.length > 0
  const path = `/transcripts/${item.recording_code}`
  return (
    <li className="grid gap-x-8 gap-y-3 px-5 py-5 lg:grid-cols-[270px_1fr]">
      <div className="min-w-0">
        <h3 className="font-semibold">
          <Link to={path} className="text-primary hover:underline">
            {item.title}
          </Link>
        </h3>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
          <span className="font-mono">{item.recording_code}</span>
        </p>
        <p className="mt-1.5 text-[13px] text-muted-foreground">
          {languageLabel(item.language)}, {formatDuration(item.duration_seconds)}
          <br />
          {engineLabel(item.engine)}
          <br />
          {formatDateTime(item.analyzed_at)}
        </p>
      </div>
      <div className="min-w-0 space-y-4">
        {item.summary && <p>{item.summary}</p>}
        {item.note && <p className="rounded-md bg-medium-soft px-3 py-2.5 text-[13px]">{item.note}</p>}
        {item.findings.map((finding) => (
          <div key={finding.alert_code}>
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <PriorityBadge priority={finding.priority} />
              <span className="font-medium">{CATEGORY_LABEL[finding.category]}</span>
              <Link
                to={`${path}?focus=${finding.alert_code}`}
                className="font-mono text-[13px] text-primary hover:underline"
              >
                {finding.alert_code}
              </Link>
            </p>
            <Passage quote={finding.quote} language={item.language} />
            <p>{finding.reasoning}</p>
          </div>
        ))}
        {item.unclear.map((open) => (
          <div key={`${open.category}-${open.quote.start_seconds}`}>
            <p className="font-medium">
              Not enough evidence for {CATEGORY_LABEL[open.category].toLowerCase()}
            </p>
            <Passage quote={open.quote} language={item.language} />
            <p>{open.reason}</p>
          </div>
        ))}
        {!flagged && (
          <p className="flex items-center gap-1.5 font-medium">
            <CircleCheck aria-hidden className="size-4 text-ok" /> No alert raised
          </p>
        )}
        {item.considered.map((weighed) => (
          <div key={weighed.quote.start_seconds}>
            {flagged && <p className="font-medium">Weighed and not flagged</p>}
            <Passage quote={weighed.quote} language={item.language} />
            <p>{weighed.reason}</p>
          </div>
        ))}
      </div>
    </li>
  )
}

function Passage({ quote, language }: { quote: Quote; language: string | null }) {
  return (
    <blockquote className="my-2 rounded-md bg-muted px-3.5 py-2.5">
      <p lang={language ?? undefined}>{quote.text}</p>
      {quote.translation && (
        <p className="mt-1 text-muted-foreground">
          <Translation>{quote.translation}</Translation>
        </p>
      )}
      <footer className="mt-1 font-mono text-[13px] text-muted-foreground">
        {formatDuration(quote.start_seconds)}
      </footer>
    </blockquote>
  )
}
