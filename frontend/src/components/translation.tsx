import type { ReactNode } from 'react'

/** The English help below an original line. Officers must not take it for what was said. */
export function Translation({ children }: { children: ReactNode }) {
  return (
    <>
      <span className="text-[12px] font-medium">English, may be wrong: </span>
      {children}
    </>
  )
}
