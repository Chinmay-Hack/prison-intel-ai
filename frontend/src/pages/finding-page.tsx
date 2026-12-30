import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { FormModal } from '@/components/form-modal'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { formatDateTime, list } from '@/lib/format'
import { useSave } from '@/lib/use-save'

export default function FindingPage() {
  const { code = '' } = useParams()
  const key = ['finding', code]
  const [answering, setAnswering] = useState(false)
  const save = useSave()
  const { data, error, refetch } = useQuery({ queryKey: key, queryFn: () => api.finding(code) })
  return (
    <div className="max-w-4xl space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/findings">
          <ArrowLeft /> All findings
        </Link>
      </Button>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : !data ? (
        <Skeleton className="h-80" />
      ) : (
        <>
          <header className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <h1 className="text-[22px] font-semibold tracking-tight">{data.title}</h1>
              <p className="text-[13px] text-muted-foreground">
                <span className="font-mono">{data.code}</span>,{' '}
                {list(`from ${data.author}`, `to ${data.recipient}`, data.facility, formatDateTime(data.created_at))}
              </p>
            </div>
            {data.can_answer && <Button onClick={() => setAnswering(true)}>Answer</Button>}
          </header>
          <Card>
            <CardHeader title="Finding" description="An analyst's view for a person to weigh. It proves nothing by itself." />
            <p className="px-5 pb-5 break-words whitespace-pre-line">{data.body}</p>
          </Card>
          <Card>
            <CardHeader title="Records it rests on" />
            <ul className="flex flex-wrap gap-x-4 gap-y-1 px-5 pb-5 font-mono text-[13px]">
              {data.recording_codes.map((item) => (
                <li key={item}>
                  <Link to={`/transcripts/${item}`} className="text-primary hover:underline">
                    {item}
                  </Link>
                </li>
              ))}
              {data.alert_codes.map((item) => (
                <li key={item}>
                  <Link to={`/alerts/${item}`} className="text-primary hover:underline">
                    {item}
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader
              title="Answer"
              description={data.answered_at ? list(data.answered_by, formatDateTime(data.answered_at)) : 'Not answered yet'}
            />
            {data.answer && <p className="px-5 pb-5 break-words whitespace-pre-line">{data.answer}</p>}
          </Card>
          {answering && (
            <FormModal
              title="Answer this finding"
              description="The analyst sees your answer. Alerts and incidents stay as they are until you change them there."
              note="Your answer"
              submitLabel="Send answer"
              onSubmit={(note) => save(api.answerFinding(code, note), key)}
              onClose={() => setAnswering(false)}
            />
          )}
        </>
      )}
    </div>
  )
}
