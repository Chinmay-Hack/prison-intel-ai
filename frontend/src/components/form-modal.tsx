import { useMutation } from '@tanstack/react-query'
import { type ReactNode, useId, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Modal } from '@/components/ui/modal'
import { Textarea } from '@/components/ui/textarea'
import { errorMessage } from '@/lib/api'

/** The server refuses anything shorter, so the button stays off until then. */
const SHORTEST_NOTE = 5

/** A step that is saved when the officer confirms. Stays open and says why if it fails. */
export function FormModal({
  title,
  description,
  submitLabel,
  note: noteLabel,
  ready = true,
  onSubmit,
  onClose,
  children,
}: {
  title: string
  description: ReactNode
  submitLabel: string
  /** Label of the required explanation. Leave out when the step needs none. */
  note?: string
  /** False while something else in the form is still missing. */
  ready?: boolean
  onSubmit: (note: string) => Promise<unknown>
  onClose: () => void
  children?: ReactNode
}) {
  const [note, setNote] = useState('')
  const id = useId()
  const text = note.trim()
  const complete = ready && (!noteLabel || text.length >= SHORTEST_NOTE)
  const save = useMutation({ mutationFn: () => onSubmit(text), onSuccess: onClose })

  return (
    <Modal title={title} description={description} onClose={onClose}>
      <form
        className="mt-4 space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          if (complete && !save.isPending) save.mutate()
        }}
      >
        {children}
        {noteLabel && (
          <div>
            <label htmlFor={id} className="font-medium">
              {noteLabel}
            </label>
            <Textarea
              id={id}
              value={note}
              maxLength={2000}
              aria-describedby={`${id}-hint`}
              onChange={(event) => setNote(event.target.value)}
              className="mt-1.5"
            />
            <p id={`${id}-hint`} className="mt-1 text-[13px] text-muted-foreground">
              Required. Saved with your name and the time, and cannot be edited later.
            </p>
          </div>
        )}
        {save.error && (
          <p role="alert" className="text-destructive">
            {errorMessage(save.error)}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={!complete || save.isPending}>
            {save.isPending ? 'Saving' : submitLabel}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
