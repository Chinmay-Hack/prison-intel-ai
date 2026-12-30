import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Textarea } from '@/components/ui/textarea'
import { errorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import type { Remark } from '@/lib/types'

/** Officers' notes, newest first. They can be added but never edited or removed. */
export function RemarksCard({
  remarks,
  onAdd,
}: {
  remarks: Remark[]
  /** Missing when the signed-in user may not add one. */
  onAdd?: (body: string) => Promise<unknown>
}) {
  const [body, setBody] = useState('')
  const add = useMutation({
    mutationFn: async () => onAdd?.(body.trim()),
    onSuccess: () => setBody(''),
  })
  return (
    <Card>
      <CardHeader title="Officer remarks" description="Notes stay on the record and cannot be edited" />
      <div className="px-5 pb-5">
        {onAdd && (
          <form
            onSubmit={(event) => {
              event.preventDefault()
              if (body.trim().length > 1 && !add.isPending) add.mutate()
            }}
          >
            <Textarea
              aria-label="New remark"
              placeholder="What did you check, hear or decide to follow up?"
              value={body}
              maxLength={2000}
              onChange={(event) => setBody(event.target.value)}
              className="min-h-18"
            />
            {add.error && (
              <p role="alert" className="mt-2 text-destructive">
                {errorMessage(add.error)}
              </p>
            )}
            <Button
              type="submit"
              variant="outline"
              size="sm"
              className="mt-2"
              disabled={body.trim().length < 2 || add.isPending}
            >
              Add remark
            </Button>
          </form>
        )}
        {remarks.length === 0 ? (
          <p className="mt-4 text-muted-foreground">No remarks yet.</p>
        ) : (
          <ul className="mt-4 divide-y border-t">
            {remarks.toReversed().map((remark) => (
              <li key={remark.id} className="py-3 last:pb-0">
                <p className="break-words whitespace-pre-line">{remark.body}</p>
                <p className="mt-1 text-[13px] text-muted-foreground">
                  {remark.author}, {remark.author_role},{' '}
                  <time dateTime={remark.created_at}>{formatDateTime(remark.created_at)}</time>
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  )
}
