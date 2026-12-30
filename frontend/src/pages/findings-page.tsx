import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Check } from '@/components/field'
import { Pager } from '@/components/pager'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { PageTitle } from '@/features/dashboard/figures'
import { SubmitFindingModal } from '@/features/findings/submit-modal'
import { api } from '@/lib/api'
import { formatDateTime, list, plural } from '@/lib/format'
import { pageFrom, useUrlParams } from '@/lib/url-params'

const PAGE_SIZE = 15

export default function FindingsPage() {
  const [search, update] = useUrlParams()
  const writes = useCan()('findings.submit')
  // An alert or transcript page can open the form with its record filled in.
  const from = [search.get('alert'), search.get('recording')].filter((code): code is string => Boolean(code))
  const [writing, setWriting] = useState(writes && from.length > 0)
  const open = search.get('open') === '1'
  const query = { open_only: open || undefined, page: pageFrom(search), page_size: PAGE_SIZE }
  const { data, error, refetch } = useQuery({
    queryKey: ['findings', query],
    queryFn: () => api.findings(query),
    placeholderData: keepPreviousData,
  })
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  return (
    <div className="space-y-5">
      <PageTitle
        title={writes ? 'My Findings' : 'Analyst Findings'}
        action={
          writes && (
            <Button onClick={() => setWriting(true)}>
              <Plus /> New finding
            </Button>
          )
        }
      >
        {writes
          ? 'What you concluded from past conversations, sent to the person who can act on it.'
          : 'What analysts concluded from past conversations. A finding never changes an alert by itself.'}
      </PageTitle>
      <Card>
        <CardHeader
          title="Findings"
          description={data ? `${plural(data.total, 'finding')}` : 'Loading'}
          action={
            <Check
              checked={open}
              onChange={(checked) => update({ open: checked ? '1' : undefined })}
              label="Only without an answer"
            />
          }
        />
        {error && !data ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : !data ? (
          <Skeleton className="mx-5 mb-5 h-40" />
        ) : data.items.length === 0 ? (
          <EmptyState>
            <p>{open ? 'Every finding has an answer.' : writes ? 'You have not sent a finding yet.' : 'No finding was sent yet.'}</p>
          </EmptyState>
        ) : (
          <ul className="divide-y border-t">
            {data.items.map((item) => (
              <li key={item.code} className="flex flex-wrap justify-between gap-x-6 gap-y-1 px-5 py-3">
                <div className="min-w-0">
                  <Link to={`/findings/${item.code}`} className="font-medium text-primary hover:underline">
                    {item.title}
                  </Link>
                  <p className="text-[13px] text-muted-foreground">
                    <span className="font-mono">{item.code}</span>,{' '}
                    {list(`from ${item.author}`, `to ${item.recipient}`, item.facility, plural(item.records, 'record'))}
                  </p>
                </div>
                <p className="text-right text-[13px]">
                  {item.answered_at ? 'Answered' : <span className="font-medium">Not answered yet</span>}
                  <span className="block text-muted-foreground">{formatDateTime(item.created_at)}</span>
                </p>
              </li>
            ))}
          </ul>
        )}
        <Pager page={query.page} pages={pages} onPage={(page) => update({ page: String(page) })} />
      </Card>
      {writing && (
        <SubmitFindingModal
          records={from}
          onClose={() => {
            setWriting(false)
            update({ alert: undefined, recording: undefined })
          }}
        />
      )}
    </div>
  )
}
