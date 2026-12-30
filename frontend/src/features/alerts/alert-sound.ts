/** A short sound made in the browser, so there is no file to load. On until it is switched off. */
const KEY = 'alert-sound'
const listeners = new Set<() => void>()
let context: AudioContext | undefined

async function ring(urgent: boolean) {
  if (!('AudioContext' in window)) return
  context ??= new AudioContext()
  // Browsers keep a page silent until the first click or key press on it. The wait ends then,
  // which can be much later: a sound that late would announce nothing.
  const asked = Date.now()
  await context.resume()
  if (Date.now() - asked > 3000) return
  const start = context.currentTime + 0.05
  for (let i = 0; i < (urgent ? 4 : 2); i++) {
    const at = start + i * 0.22
    const tone = context.createOscillator()
    const volume = context.createGain()
    tone.frequency.value = i % 2 ? 660 : 880
    volume.gain.setValueAtTime(0.0001, at)
    volume.gain.exponentialRampToValueAtTime(0.25, at + 0.02)
    volume.gain.exponentialRampToValueAtTime(0.0001, at + 0.2)
    tone.connect(volume).connect(context.destination)
    tone.start(at)
    tone.stop(at + 0.21)
  }
}

export const alertSound = {
  subscribe: (listener: () => void) => {
    listeners.add(listener)
    return () => void listeners.delete(listener)
  },
  isOn: () => localStorage.getItem(KEY) !== 'off',
  /** Switching it on plays it once, so the officer knows what to listen for. */
  set: (on: boolean) => {
    localStorage.setItem(KEY, on ? 'on' : 'off')
    for (const listener of listeners) listener()
    if (on) void ring(false)
  },
  play: (urgent: boolean) => {
    if (alertSound.isOn()) void ring(urgent)
  },
}
