import { LoaderCircle, Pause, Play, RotateCcw, RotateCw } from 'lucide-react'
import { type Ref, useEffect, useImperativeHandle, useRef, useState } from 'react'
import WaveSurfer from 'wavesurfer.js'
import RegionsPlugin from 'wavesurfer.js/dist/plugins/regions.esm.js'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { api } from '@/lib/api'
import { formatDuration } from '@/lib/format'
import type { Priority } from '@/lib/types'

export interface PlayerHandle {
  seek: (seconds: number, play?: boolean) => void
  /** Plays one passage and stops at its end. */
  playRange: (start: number, end: number) => void
}

export interface Mark {
  start: number
  end: number
  priority: Priority
}

const SPEEDS = ['0.75', '1', '1.25', '1.5'] as const
const SPEED_OPTIONS = SPEEDS.map((value) => ({ value, label: `${value}×` }))
const SKIP_SECONDS = 5

const cssColor = (name: string) =>
  getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim()

/**
 * Waveform and playback. The outline comes from the server, so the browser streams only the
 * audio it plays instead of decoding the whole file first.
 */
export function Player({
  ref,
  code,
  peaks,
  duration,
  marks,
  onTime,
}: {
  ref: Ref<PlayerHandle>
  code: string
  peaks: number[]
  duration: number
  /** Evidence, shaded on the waveform. Keep the array stable between renders. */
  marks: Mark[]
  onTime: (seconds: number) => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const wave = useRef<WaveSurfer | null>(null)
  const report = useRef(onTime)
  const [ready, setReady] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [failed, setFailed] = useState(false)
  const [time, setTime] = useState(0)
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>('1')

  useEffect(() => {
    report.current = onTime
  }, [onTime])

  useEffect(() => {
    const regions = RegionsPlugin.create()
    const player = WaveSurfer.create({
      container: container.current!,
      url: api.recordingAudioUrl(code),
      peaks: [peaks],
      duration,
      height: 72,
      barWidth: 2,
      barGap: 2,
      barRadius: 2,
      waveColor: cssColor('navy-300'),
      progressColor: cssColor('primary'),
      cursorColor: cssColor('navy-900'),
      cursorWidth: 2,
      dragToSeek: true,
      plugins: [regions],
    })
    wave.current = player
    const move = (seconds: number) => {
      setTime(seconds)
      report.current(seconds)
    }
    player.on('ready', () => {
      setReady(true)
      for (const { start, end, priority } of marks)
        regions.addRegion({
          start,
          end,
          color: `color-mix(in srgb, ${cssColor(priority)} 20%, transparent)`,
          drag: false,
          resize: false,
        })
    })
    player.on('play', () => setPlaying(true))
    player.on('pause', () => setPlaying(false))
    player.on('finish', () => setPlaying(false))
    player.on('timeupdate', move)
    player.on('seeking', move)
    player.on('error', () => setFailed(true))
    return () => {
      wave.current = null
      setReady(false)
      setPlaying(false)
      player.destroy()
    }
  }, [code, peaks, duration, marks])

  const start = () => {
    // A browser refuses to start audio before the first click on the page. Not an error here.
    wave.current?.play().catch(() => setPlaying(false))
  }

  useImperativeHandle(ref, () => ({
    seek: (seconds, play = false) => {
      wave.current?.setTime(seconds)
      if (play) start()
    },
    playRange: (from, to) => {
      wave.current?.play(from, to).catch(() => setPlaying(false))
    },
  }))

  const skip = (seconds: number) =>
    wave.current?.setTime(Math.min(duration, Math.max(0, time + seconds)))

  if (failed)
    return (
      <p role="alert" className="px-5 py-8 text-center">
        The audio could not be played. Refresh the page to try again.
      </p>
    )
  return (
    <div className="px-5 py-4">
      <div ref={container} aria-hidden className="min-h-18" />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          size="icon"
          aria-label={playing ? 'Pause' : 'Play'}
          disabled={!ready}
          onClick={() => (playing ? wave.current?.pause() : start())}
        >
          {ready ? playing ? <Pause /> : <Play /> : <LoaderCircle className="animate-spin" />}
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Back ${SKIP_SECONDS} seconds`}
          disabled={!ready}
          onClick={() => skip(-SKIP_SECONDS)}
        >
          <RotateCcw />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Forward ${SKIP_SECONDS} seconds`}
          disabled={!ready}
          onClick={() => skip(SKIP_SECONDS)}
        >
          <RotateCw />
        </Button>
        <p className="ml-1 font-mono text-[13px] tabular-nums">
          {formatDuration(time)}
          <span className="text-muted-foreground"> / {formatDuration(duration)}</span>
        </p>
        <Select
          label="Playback speed"
          value={speed}
          options={SPEED_OPTIONS}
          onValueChange={(value) => {
            setSpeed(value)
            wave.current?.setPlaybackRate(Number(value))
          }}
          className="ml-auto w-22"
        />
      </div>
    </div>
  )
}
