// The page one phone uses to join a call.
// Voice to the other phone: WebRTC, directly. The same microphone also goes to the computer of the
// prison over HTTPS, in numbered pieces that are repeated until they are confirmed.

const $ = (id) => document.getElementById(id)
const wait = (ms) => new Promise((done) => setTimeout(done, ms))
const show = (id, on = true) => ($(id).hidden = !on)

const LONGEST_QUEUE_SECONDS = 60
const BEFORE_CALL_SECONDS = 3 // kept until the page knows when the call began
const MOST_PIECES = 16 // in one request, 4 seconds
const side = location.pathname === '/prison' ? 'prison' : 'visitor'
const other = side === 'prison' ? 'visitor' : 'prisoner'
const WAITING = `Waiting for ${other}`
const GOODBYE = {
  officer_ended: 'The officer ended the call.',
  cancelled: 'The officer cancelled the call.',
  hung_up: 'The call was ended.',
  lost: 'The call ended because one phone lost its connection.',
  time_limit: 'The call reached the longest time allowed.',
  not_joined: 'The call ended because nobody joined in time.',
  failed: 'The call ended because of an error on the computer.',
}

let key = sessionStorage.getItem('key')
let mic, context, meters
let line, round = 0, early = [], redial
let link = 'new'
let over = false
let offset = null, bestTrip = Infinity // call seconds minus this phone's clock
const queue = []
let number = 0, dropped = 0

class Refused extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function ask(path, { body, raw, method = 'POST', patience = 8000 } = {}) {
  const reply = await fetch(path, {
    method,
    headers: { 'X-Call-Key': key ?? '', ...(body && { 'Content-Type': 'application/json' }) },
    body: raw ?? (body && JSON.stringify(body)),
    signal: AbortSignal.timeout(patience),
    cache: 'no-store',
  })
  const answer = await reply.json().catch(() => ({}))
  if (!reply.ok) throw new Refused(reply.status, answer.detail ?? 'Something went wrong.')
  return answer
}

function say(title, text = '') {
  if ($('title').textContent !== title) $('title').textContent = title
  if ($('text').textContent !== text) $('text').textContent = text
}
function problem(text) {
  $('problem').textContent = text ?? ''
  show('problem', Boolean(text))
}
function status(text, on = false) {
  if ($('status').textContent !== text) $('status').textContent = text
  $('status').classList.toggle('on', on)
}
/** Visitors are not told which telephone they reached, so only the prisoner side sees one. */
function introduce({ telephone }) {
  $('telephone').textContent = telephone ?? ''
}

function finish(title, text) {
  if (over) return
  over = true // the last sound is still sent, see keepSending
  sessionStorage.removeItem('key')
  clearTimeout(redial)
  line?.close()
  mic?.getTracks().forEach((track) => track.stop())
  context?.close()
  for (const id of ['meter', 'controls', 'notice', 'join', 'again']) show(id, false)
  problem()
  status('Not connected')
  say(title, text)
}
const ended = (reason) => finish('Call ended', GOODBYE[reason] ?? 'You can close this page.')

// --- Opening the page

const SCAN = "Scan the QR code on the prison officer's screen with the camera of this phone."
const OLD_QR = 'The call has ended, somebody has already joined, or the time to join is over. Please ask the prison officer.'
const NO_ANSWER = 'The computer does not answer. Check that this phone is on the right Wi-Fi.'

async function open() {
  // The QR code brings a token for one call and one side. It does not stay in the address bar.
  const token = location.hash.slice(1)
  history.replaceState(null, '', location.pathname)
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection)
    return finish('This browser cannot join', 'Open this page in Chrome on Android or Safari on iPhone.')
  if (token) {
    say('Join the call', 'One moment.')
    try {
      const place = await ask('/call/open', { body: { side, token } })
      introduce(place)
      return ready(
        side === 'prison' ? `Call on ${place.telephone}` : 'Join the call',
        'Tap Start Call and allow the microphone.', 'ಕರೆ ಪ್ರಾರಂಭಿಸಿ', 'Start Call', token)
    } catch (error) {
      if (!(error instanceof Refused) || error.status === 429) {
        finish('Not possible now', reason(error))
        $('again').onclick = () => (location.hash = token) // loads the page again, see below
        return show('again')
      }
      // This phone may be in the call already, and only its page was loaded again.
      if (!key) return finish('This QR code does not work', OLD_QR)
    }
  }
  if (key) {
    try {
      const place = await ask('/call/state', { body: { link: 'new', dropped_seconds: 0 } })
      if (place.over) return ended(place.over)
      introduce(place)
      return ready('Continue the call', 'The page was closed or loaded again. Your place is still free.',
        'ಮುಂದುವರಿಸಿ', 'Continue')
    } catch (error) {
      if (!(error instanceof Refused)) {
        const mine = key
        finish('No connection', NO_ANSWER)
        sessionStorage.setItem('key', mine)
        return show('again')
      }
    }
  }
  finish(token ? 'This QR code does not work' : 'Scan the QR code', token ? OLD_QR : SCAN)
}

function ready(title, text, kannada, english, token) {
  $('speaker').textContent = side === 'prison' ? 'Prisoner side' : 'Visitor side'
  say(title, text)
  $('join').firstElementChild.textContent = kannada
  $('join').lastChild.textContent = ` ${english}`
  for (const id of ['speaker', 'notice', 'join']) show(id)
  $('join').onclick = () => enter(token)
}

/** `token` is empty when this phone already has its place. */
async function enter(token) {
  const stay = (text) => {
    $('join').disabled = false
    status('Not connected')
    problem(text)
  }
  $('join').disabled = true
  problem()
  status('Connecting')
  try {
    // The microphone before the place: without it the place must not be taken.
    mic ??= await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    })
  } catch {
    return stay('The microphone is not allowed. Allow it for this page in the browser, then try again.')
  }
  try {
    if (token) {
      const place = await ask('/call/join', { body: { side, token } })
      key = place.key
      sessionStorage.setItem('key', key)
      introduce(place)
      // When a later step fails, the next tap goes on with this place.
      $('join').onclick = () => enter()
    }
    // A page that was loaded again must not repeat numbers it has used before.
    number = Number(sessionStorage.getItem('number') ?? 0) + 1000
    sessionStorage.setItem('number', number)
    await capture()
    await ask('/call/ready')
  } catch (error) {
    if (error instanceof Refused && error.status === 404) return finish('This QR code does not work', OLD_QR)
    if (error instanceof Refused && [401, 410].includes(error.status))
      return finish('You are not in the call', error.message)
    return stay(reason(error))
  }
  show('notice', false)
  show('join', false)
  show('controls')
  waitForOther()
  stayAwake()
  keepReporting()
  keepReading()
  keepSending()
  draw()
}

function waitForOther() {
  status('Joined', true)
  say(WAITING, `You have joined. The call begins when the ${other} has joined too.`)
}

const reason = (error) => (error instanceof Refused ? error.message : NO_ANSWER)

async function stayAwake() {
  const lock = () => navigator.wakeLock?.request('screen').catch(() => {})
  lock()
  document.addEventListener('visibilitychange', () => {
    if (document.hidden || over) return
    lock()
    context.resume()
  })
}

// --- The microphone, for the transcript

async function capture() {
  if (context) return context.resume()
  try {
    context = new AudioContext({ sampleRate: 16000 })
    context.createMediaStreamSource(mic)
  } catch { // some browsers cannot change the rate of a microphone. The computer does it then.
    context?.close()
    context = new AudioContext()
  }
  await context.resume()
  await context.audioWorklet.addModule('/capture.js')
  const source = context.createMediaStreamSource(mic)
  const worklet = new AudioWorkletNode(context, 'capture', { numberOfOutputs: 0 })
  worklet.port.onmessage = ({ data }) => {
    if (over) return
    // How long ago this was, on the clock of the audio thread, taken from this phone's clock.
    const recorded = performance.now() / 1000 - (context.currentTime - data.began)
    queue.push({ at: recorded, sound: data.sound })
    if (offset === null) { // not sent: what was said before the call began is thrown away
      if (queue.length > BEFORE_CALL_SECONDS * 4) queue.shift()
      return
    }
    while (queue.length && queue[0].at + offset < -0.25) queue.shift()
    const longest = LONGEST_QUEUE_SECONDS * 4
    if (queue.length > longest) dropped += queue.splice(0, queue.length - longest).length / 4
  }
  source.connect(worklet)
  meters = { mine: meter(source) }
  // Without this a phone call or another app can stop the sound for good.
  context.onstatechange = () => { if (!over && context.state !== 'running') context.resume().catch(() => {}) }
}

async function keepSending() {
  let batch = null, failed = 0
  while (!over || batch || queue.length) {
    if (!batch) {
      if (offset === null && over) return
      if (!queue.length || offset === null || queue[0].at + offset < -0.25) {
        await wait(60)
        continue
      }
      // Only pieces that follow each other directly may share one request. A repeated request must
      // be exactly the same, because the computer ignores a number it has already seen.
      let count = 1
      while (count < Math.min(MOST_PIECES, queue.length) &&
        Math.abs(queue[count].at - queue[count - 1].at - 0.25) < 0.1) count++
      batch = { pieces: queue.splice(0, count), number: ++number }
      if (!over) sessionStorage.setItem('number', number)
    }
    const { pieces } = batch
    const query = new URLSearchParams({
      number: batch.number, start: (pieces[0].at + offset).toFixed(3), rate: context.sampleRate,
    })
    try {
      await ask(`/call/sound?${query}`, { raw: new Blob(pieces.map((piece) => piece.sound)) })
      batch = null
      failed = 0
    } catch (error) {
      if (error instanceof Refused && error.status === 401) return finish('You left the call', error.message)
      if (error instanceof Refused && error.status < 500 && error.status !== 429) {
        dropped += pieces.length / 4 // it would be refused every time
        batch = null
      } else if (over && ++failed > 5) return
      await wait(500)
    }
  }
}

// --- The state of the call

async function keepReporting() {
  let missed = 0
  while (!over) {
    const asked = performance.now()
    try {
      const state = await ask('/call/state', { body: { link, dropped_seconds: dropped }, patience: 5000 })
      const now = performance.now(), trip = now - asked
      missed = 0
      if (state.seconds !== null && (offset === null || trip < bestTrip)) {
        bestTrip = trip // the quickest answer tells the time best
        offset = state.seconds - (asked + trip / 2) / 1000
      }
      if (state.over) return ended(state.over)
      describe(state.other)
    } catch (error) {
      if (error instanceof Refused && error.status === 401) return finish('You left the call', error.message)
      if (++missed > 1) status('Connection lost')
      if (missed > 1) problem('No connection to the computer. Trying again. What you say is kept.')
    }
    await wait(offset === null ? 500 : 2000)
  }
}

function describe(there) {
  if (offset === null) {
    problem()
    return waitForOther()
  }
  show('meter')
  const talking = there === 'connected' && link === 'connected'
  status(talking ? 'Connected' : 'Connecting', talking)
  problem(dropped >= 1 ? `${Math.round(dropped)} seconds could not be sent because the connection was gone too long.` : null)
  if (there !== 'connected') say(WAITING, 'The other phone lost its connection.')
  else if (link === 'connected') say('You are connected', 'Speak normally. Keep this page open.')
  else if (link === 'failed')
    say('No sound between the phones', 'This Wi-Fi may keep phones apart. Use the hotspot of the computer or of another phone. Trying again.')
  else say('Connecting the voices', 'One moment.')
}

// --- The voice between the phones

async function keepReading() {
  let after = 0
  while (!over) {
    try {
      const { events } = await ask(`/call/events?after=${after}`, { method: 'GET', patience: 20000 })
      for (const event of events) {
        after = event.id
        await take(event).catch((error) => console.warn('signal', event.type, error.message))
      }
    } catch (error) {
      if (error instanceof Refused && error.status === 401) return finish('You left the call', error.message)
      await wait(1000)
    }
  }
}

async function take({ type, round: number, data }) {
  if (type === 'ended') return ended(data.reason)
  if (type === 'connect') return dial(number, data.calls)
  if (number !== round || !line) return
  if (type === 'candidate') {
    if (line.remoteDescription) return line.addIceCandidate(data)
    return early.push(data)
  }
  await line.setRemoteDescription(data)
  for (const candidate of early.splice(0)) await line.addIceCandidate(candidate)
  if (type === 'offer') {
    await line.setLocalDescription()
    send('answer', line.localDescription)
  }
}

const send = (type, data, at = round) =>
  ask('/call/signal', { body: { type, round: at, data } }).catch(() => wait(500).then(() =>
    ask('/call/signal', { body: { type, round: at, data } }))).catch(() => {})

async function dial(number, calls) {
  clearTimeout(redial)
  line?.close()
  round = number
  early = []
  link = 'connecting'
  // No outside server helps to connect: both phones are on the same network.
  const mine = (line = new RTCPeerConnection({ iceServers: [] }))
  mic.getTracks().forEach((track) => mine.addTrack(track, mic))
  mine.onicecandidate = ({ candidate }) => candidate && send('candidate', candidate.toJSON(), number)
  mine.ontrack = ({ streams, track }) => {
    const stream = streams[0] ?? new MediaStream([track])
    $('voice').srcObject = stream
    $('voice').play().catch(() => {})
    meters.theirs = meter(context.createMediaStreamSource(stream))
  }
  const again = (seconds) => {
    clearTimeout(redial)
    redial = setTimeout(() => {
      if (!over && mine === line && mine.connectionState !== 'connected') {
        link = 'failed'
        ask('/call/ready').catch(() => again(5))
      }
    }, seconds * 1000)
  }
  mine.onconnectionstatechange = () => {
    if (mine !== line) return
    if (mine.connectionState === 'connected') {
      link = 'connected'
      clearTimeout(redial)
    } else if (mine.connectionState === 'failed') {
      link = 'failed'
      again(calls ? 1 : 6) // one side redials, the other only if that does not help
    } else if (mine.connectionState === 'disconnected') again(calls ? 4 : 9)
  }
  again(calls ? 15 : 20)
  if (calls) {
    await mine.setLocalDescription()
    send('offer', mine.localDescription, number)
  }
}

// --- What the screen shows

function meter(source) {
  const node = context.createAnalyser()
  node.fftSize = 512
  source.connect(node)
  const values = new Float32Array(node.fftSize)
  return () => {
    node.getFloatTimeDomainData(values)
    return Math.min(1, 5 * Math.sqrt(values.reduce((sum, value) => sum + value * value, 0) / values.length))
  }
}

function draw() {
  if (over) return
  if (offset !== null) {
    const seconds = Math.max(0, Math.floor(performance.now() / 1000 + offset))
    $('time').textContent = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
  }
  $('mine').style.transform = `scaleX(${meters.mine()})`
  $('theirs').style.transform = `scaleX(${meters.theirs?.() ?? 0})`
  setTimeout(() => requestAnimationFrame(draw), 80)
}

$('mute').onclick = () => {
  const muted = $('mute').getAttribute('aria-pressed') !== 'true'
  mic.getAudioTracks().forEach((track) => (track.enabled = !muted))
  $('mute').setAttribute('aria-pressed', muted)
  $('mute').textContent = muted ? 'Muted' : 'Mute'
}
$('leave').onclick = () => {
  ask('/call/leave').catch(() => {})
  ended('hung_up')
}
$('again').onclick = () => location.reload()

// Scanned again while this page is open: the browser then only changes the part after the #.
addEventListener('hashchange', () => {
  if (location.hash.length < 2) return
  if (mic && !over) history.replaceState(null, '', location.pathname) // stays in its call
  else location.reload()
})

open()
