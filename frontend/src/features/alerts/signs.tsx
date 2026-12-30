import { SIGN_LABEL } from '@/lib/labels'
import type { Sign } from '@/lib/types'

/** Why the wording deserves a closer look. Nothing is shown when it was said openly. */
export function Signs({ signs, title = true }: { signs?: Sign[]; title?: boolean }) {
  if (!signs?.length) return null
  return (
    <div className="mt-3">
      {title && <h3 className="text-[13px] font-medium">What points to a hidden meaning</h3>}
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-muted-foreground marker:text-navy-300">
        {signs.map((sign) => (
          <li key={sign}>{SIGN_LABEL[sign]}</li>
        ))}
      </ul>
    </div>
  )
}
