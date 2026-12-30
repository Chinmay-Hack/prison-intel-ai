import { plural } from '@/lib/format'
import type { LiveWork } from '@/lib/types'

/** Audio this much behind is normal: a sentence is only transcribed once it has been spoken. */
const NORMAL_DELAY_SECONDS = 10

const queued = (place: number) =>
  place === 1 ? 'Next in the queue' : `Waiting, ${plural(place - 1, 'call')} ahead`

/** Says honestly whether this call is being worked on, or is waiting for another one. */
export function workText(work: LiveWork): { speech: string; analysis: string; late: boolean } {
  const late = work.behind_seconds > NORMAL_DELAY_SECONDS
  return {
    speech: work.speech_queue
      ? `Transcription: ${queued(work.speech_queue).toLowerCase()}`
      : work.transcribing
        ? 'Transcribing'
        : late
          ? 'Transcription is catching up'
          : 'Transcription is up to date',
    analysis: work.analysis_queue
      ? `Analysis: ${queued(work.analysis_queue).toLowerCase()}`
      : work.analyzing
        ? 'Analyzing'
        : work.unread_lines
          ? `${plural(work.unread_lines, 'line')} not analyzed yet`
          : 'Analysis is up to date',
    late,
  }
}
