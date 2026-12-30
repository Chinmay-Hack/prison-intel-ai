import { useState } from 'react'
import { FormModal } from '@/components/form-modal'
import { api } from '@/lib/api'
import { VERDICT_LABEL } from '@/lib/labels'
import { type AlertDetail, VERDICTS, type Verdict } from '@/lib/types'
import { useSave } from '@/lib/use-save'
import { OfficerPicker } from './officer-picker'

const VERDICT_HELP: Record<Verdict, string> = {
  confirmed: 'The passage is what the alert says it is.',
  not_confirmed: 'In context, the passage means something else.',
  unclear: 'The recording is not enough to decide.',
}

export type AlertDialog = 'finding' | 'assign' | 'escalate' | 'resolve' | 'reopen'

/** The window for one step on an alert. */
export function AlertStepModal({
  alert,
  step,
  onClose,
}: {
  alert: AlertDetail
  step: AlertDialog
  onClose: () => void
}) {
  const save = useSave()
  const [verdict, setVerdict] = useState<Verdict>()
  const [officer, setOfficer] = useState<number[]>([])
  const { code } = alert
  const key = ['alert', code]

  if (step === 'finding')
    return (
      <FormModal
        title="Record your finding"
        description="Say what you conclude about this passage after listening. It is not a judgement of anyone’s guilt."
        note="What you heard and why you conclude this"
        submitLabel="Record finding"
        ready={Boolean(verdict)}
        onSubmit={(note) => save(api.recordFinding(code, verdict!, note), key)}
        onClose={onClose}
      >
        <fieldset>
          <legend className="font-medium">Conclusion</legend>
          <div className="mt-1.5 divide-y rounded-md border">
            {VERDICTS.map((item) => (
              <label
                key={item}
                className="flex cursor-pointer items-start gap-3 px-3 py-2.5 hover:bg-accent has-checked:bg-accent"
              >
                <input
                  type="radio"
                  name="verdict"
                  className="mt-0.5 size-4 accent-primary"
                  checked={verdict === item}
                  onChange={() => setVerdict(item)}
                />
                <span>
                  <span className="block font-medium">{VERDICT_LABEL[item]}</span>
                  <span className="block text-[13px] text-muted-foreground">
                    {VERDICT_HELP[item]}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      </FormModal>
    )
  if (step === 'assign')
    return (
      <FormModal
        title="Assign this alert"
        description="The assigned officer reviews the evidence and records the finding."
        submitLabel="Assign"
        ready={officer.length === 1 && officer[0] !== alert.assigned_officer?.id}
        onSubmit={() => save(api.assignAlert(code, officer[0]), key)}
        onClose={onClose}
      >
        <OfficerPicker
          selected={officer.length ? officer : alert.assigned_officer ? [alert.assigned_officer.id] : []}
          onChange={setOfficer}
        />
      </FormModal>
    )
  if (step === 'escalate')
    return (
      <FormModal
        title="Escalate this alert"
        description="It moves to the senior officers, and only they can resolve it."
        note="Why a senior officer needs to see this"
        submitLabel="Escalate"
        onSubmit={(reason) => save(api.escalateAlert(code, reason), key)}
        onClose={onClose}
      />
    )
  if (step === 'resolve')
    return (
      <FormModal
        title="Resolve this alert"
        description="Closes the review. It can be reopened later if something new comes up."
        note="Resolution notes"
        submitLabel="Resolve"
        onSubmit={(note) => save(api.resolveAlert(code, note), key)}
        onClose={onClose}
      />
    )
  return (
    <FormModal
      title="Reopen this alert"
      description="It returns to pending and needs a new finding. The earlier one stays in the history."
      note="Why it needs another look"
      submitLabel="Reopen"
      onSubmit={(reason) => save(api.reopenAlert(code, reason), key)}
      onClose={onClose}
    />
  )
}
