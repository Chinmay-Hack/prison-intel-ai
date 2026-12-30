import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

/** The permanent number of a telephone. Calls are joined with QR codes, not with it. */
export function AccessNumber({ number, telephone, large }: { number: string; telephone: string; large?: boolean }) {
  const [copied, setCopied] = useState(false)
  return (
    <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
      <span
        className={cn(
          'font-mono font-semibold tabular-nums',
          large ? 'text-[40px] leading-none tracking-[0.08em]' : 'text-[15px] tracking-wide',
        )}
      >
        {number}
      </span>
      <Button
        size="sm"
        variant={large ? 'outline' : 'ghost'}
        aria-label={`Copy the access number of ${telephone}`}
        onClick={async () => {
          await navigator.clipboard.writeText(number)
          setCopied(true)
          setTimeout(() => setCopied(false), 2000)
        }}
      >
        {copied ? <Check /> : <Copy />} {copied ? 'Copied' : large ? 'Copy number' : 'Copy'}
      </Button>
    </span>
  )
}
