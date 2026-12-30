/** Dates are shown in the facility's timezone, whatever the laptop is set to. */
const TIME_ZONE = 'Asia/Kolkata'

const dateTime = new Intl.DateTimeFormat('en-IN', {
  timeZone: TIME_ZONE,
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})
// Plain dates carry no time, so they are read and printed as UTC to avoid shifting a day.
const day = new Intl.DateTimeFormat('en-IN', { timeZone: 'UTC', day: 'numeric', month: 'short' })
const isoDay = new Intl.DateTimeFormat('en-CA', {
  timeZone: TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

export const formatDateTime = (iso: string) => dateTime.format(new Date(iso))

export const formatDay = (isoDate: string) => day.format(new Date(`${isoDate}T00:00:00Z`))

/** Today as YYYY-MM-DD in the facility's timezone. */
export const today = () => isoDay.format(new Date())

export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

export function daysBetween(start: string, end: string): number {
  return Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1
}

export function formatTimecode(totalSeconds: number): string {
  const seconds = Math.floor(totalSeconds)
  return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
    .map((part) => String(part).padStart(2, '0'))
    .join(':')
}

/** 01:05, or 1:02:05 once a recording passes an hour. */
export function formatDuration(totalSeconds: number): string {
  const full = formatTimecode(totalSeconds)
  return full.startsWith('00:') ? full.slice(3) : full.replace(/^0/, '')
}

export function formatSize(bytes: number): string {
  const mb = bytes / 1024 ** 2
  return mb >= 0.1 ? `${mb.toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

export function formatRelative(iso: string): string {
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60_000)
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  if (minutes < 60 * 24) return `${Math.floor(minutes / 60)} h ago`
  return formatDateTime(iso)
}

/** Joins the parts that exist. A recording may have no location, for example. */
export const list = (...parts: (string | null | undefined)[]) => parts.filter(Boolean).join(', ')

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count.toLocaleString('en-IN')} ${count === 1 ? one : many}`
}
