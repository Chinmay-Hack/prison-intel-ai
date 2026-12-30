import { useQuery } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Field } from '@/components/field'
import { FormModal } from '@/components/form-modal'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useSave } from '@/lib/use-save'

export function SubmitFindingModal({ records, onClose }: { records: string[]; onClose: () => void }) {
  const save = useSave()
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [codes, setCodes] = useState(records.join(', '))
  const [recipient, setRecipient] = useState('')
  const people = useQuery({ queryKey: ['recipients'], queryFn: api.findingRecipients })
  const sent = useRef<string>(undefined)
  const wanted = codes.split(/[\s,;]+/).filter(Boolean).map((code) => code.toUpperCase())
  const unknown = wanted.filter((code) => !/^(ALT|REC)-/.test(code))
  return (
    <FormModal
      title="Send a finding"
      description="The chosen person reads it and can answer. It does not change any alert or incident."
      submitLabel="Send finding"
      ready={title.trim().length >= 3 && body.trim().length >= 10 && wanted.length > 0 && !unknown.length && Boolean(recipient)}
      // Closing clears the address of the list, so a sent finding opens instead of that.
      onClose={() => (sent.current ? navigate(`/findings/${sent.current}`) : onClose())}
      onSubmit={async () => {
        const finding = await save(
          api.submitFinding({
            title: title.trim(),
            body: body.trim(),
            recipient_id: Number(recipient),
            alert_codes: wanted.filter((code) => code.startsWith('ALT-')),
            recording_codes: wanted.filter((code) => code.startsWith('REC-')),
          }),
        )
        sent.current = finding.code
      }}
    >
      <Field label="Title">
        {(id) => <Input id={id} value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} />}
      </Field>
      <Field label="What you found" hint="Say what the records show and what stays uncertain.">
        {(id) => (
          <Textarea id={id} value={body} maxLength={6000} onChange={(event) => setBody(event.target.value)} />
        )}
      </Field>
      <Field
        label="Conversations and alerts it rests on"
        hint={unknown.length ? `Not a conversation or alert ID: ${unknown.join(', ')}` : 'IDs such as REC-2026-0001 or ALT-2026-0001, separated by commas'}
      >
        {(id) => <Input id={id} value={codes} onChange={(event) => setCodes(event.target.value)} />}
      </Field>
      {people.error ? (
        <ErrorState error={people.error} onRetry={() => people.refetch()} />
      ) : !people.data ? (
        <Skeleton className="h-9" />
      ) : (
        <div>
          <p className="mb-1.5 font-medium">Send to</p>
          <Select
            label="Send to"
            value={recipient}
            options={people.data.map((person) => ({
              value: String(person.id),
              label: `${person.full_name}, ${person.role_label}`,
            }))}
            onValueChange={setRecipient}
            className="w-full"
          />
        </div>
      )}
    </FormModal>
  )
}
