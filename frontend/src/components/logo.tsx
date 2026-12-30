import { cn } from '@/lib/utils'

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn('size-8 shrink-0', className)}>
      <rect width="32" height="32" rx="7" fill="#fff" fillOpacity="0.1" />
      <g stroke="#fff" strokeWidth="2.6" strokeLinecap="round">
        <path d="M7 14.5v3M11.5 11v10M20.5 11v10M25 14.5v3" />
        <path d="M16 7v18" stroke="#7ea6fa" />
      </g>
    </svg>
  )
}

/** For navy surfaces. */
export function Logo() {
  return (
    <span className="flex items-center gap-2.5 text-white">
      <LogoMark />
      <span className="text-[15px] font-semibold tracking-tight">Prison Intel AI</span>
    </span>
  )
}
