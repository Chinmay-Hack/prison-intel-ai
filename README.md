# Prison Intel AI

Intelligent voice. Contextual awareness. Safer prisons.

A prototype for problem **PS-07** of the District Innovation Hackathon 2026. It helps authorized
prison officers review calls from the inmate telephones of a prison, recorded or live: transcribe
them, understand them in context, raise alerts linked to evidence, and record what an officer
decided. A telephone ID such as `PHONE-001` names a station, never a person.

AI findings are indications that need human review. The system never decides guilt, identity or
disciplinary action, and it accepts authorized audio sources only.

## What works today

| Area | State |
|---|---|
| Sign-in, sessions, four separate roles, limits by facility, audit log | Working |
| Facilities, and telephones: add one, several or a numbered series, edit, switch on and off, call history per telephone | Working |
| Real-time calls between two phones: each side joins by scanning its own QR code, both talk and hear each other, transcript and alerts during the call | Working between two separate browsers on one computer. Two physical phones still have to be tried |
| Several telephones at the same time, each call with its own transcript, AI context and alerts | Working, up to three |
| Dashboards: a different one for each role ([docs/ROLES.md](docs/ROLES.md)), with KPIs, trend, categories, filters, search, alert table and detail | Working |
| Alert CSV export | Working |
| Live system health checks | Working |
| Recorded audio: upload, Faster-Whisper transcription, waveform and transcript viewer | Working |
| Contextual analysis by a local AI model, with evidence-linked alerts | Working. Runs on this computer through Ollama |
| Fixed emergency phrases, checked at once and labelled as not AI | Working |
| Alert Center: evidence review, assignment, remarks, escalation, officer findings, resolution | Working |
| Notifications on every page for officers and superintendents: pop-up and sound for high and critical alerts, counter of the pending alerts this user has not seen yet. Seeing an alert does not review it | Working |
| Incidents: linked alerts, responsible officers, history, resolution | Working |
| Audit trail that cannot be edited, with a screen for administrators | Working |
| Two sides of a call on separate channels: prisoner side (Speaker A) and visitor side (Speaker B) | Working. The side comes from how the phone joined, never from the voice |
| Two voices on one mixed channel | Estimated, as Speaker 1 and 2, or *Speaker unknown*. Weak on noisy telephone audio |
| Kannada, English and Hindi in one call | Working, detected per stretch of speech. Accuracy is limited, see the evaluation |
| Reports by telephone, block, category, officer and incident, with CSV and print | Working |
| Encrypted audio and conversation text, optional automatic deletion | Working |
| Demo and Testing: prerecorded conversations played as if they were calls | Working |
| AI status: model, GPU share and connection check on Live Monitoring and AI Intelligence | Working |
| My profile: each officer's own photo, name, contact details and password, opened from the menu at the top right | Working |
| Account management: create, change, switch off, set a first password | Working, for administrators |
| Resetting an administrator's forgotten password | Working, only with a command on this computer |
| Connection to a real prison telephone system | Not built. Needs the prison's equipment and legal approval |

Every record in the seeded database is fictional. The screens do not mark them; the database and the CSV
export of alerts do (*DEMO DATA*). Those alerts were
written by hand for the demo; no AI model produced them. Recordings you upload are transcribed
and analyzed for real.

## First-time setup (Windows PowerShell)

You need Python 3.11, Node.js 22 or newer, Docker Desktop running, and
[Ollama](https://ollama.com/download).

```powershell
cd "C:\Prison Intel AI\backend"
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.setup_env
docker compose -f ..\docker-compose.yml --env-file .env up -d --wait
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m app.seed --telephones
cd ..\frontend
npm install
```

`setup_env` writes `backend\.env` with generated secrets. Git ignores that file. It holds
`DATA_ENCRYPTION_KEY`, which locks all audio and conversation text. **Keep a copy of this key in a safe
place: without it nobody can read the stored conversations again.**

Then download the speech model once (about 3 GB, from Hugging Face). Transcription runs on this
computer and needs no internet afterwards.

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.download_model
```

Two small models (33 MB) tell voices apart when both people are on one channel. Without them such lines
say *Speaker unknown*:

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.download_model --speakers
```

Download the language model once (2.5 GB):

```powershell
ollama pull qwen3:4b
```

The first start of the model took about 95 seconds here, because the NVIDIA driver prepares code for the
GPU once. Later starts take seconds. Start it once before a demo.

`large-v3` wants an NVIDIA GPU. On another laptop, set `WHISPER_MODEL=small`
in `backend\.env` before downloading. Without a GPU the app uses the processor, which is slower.

## Contextual analysis

Qwen3 (`qwen3:4b`, 4-bit) reads each conversation on this computer, through Ollama. No audio or transcript leaves the
computer and no key is needed.

1. The model gets the whole conversation as numbered lines and answers in a fixed JSON form.
2. The server checks the form, then looks for every quote in the stored transcript. A quote that was
   never said is thrown away. Times always come from the transcript, never from the model.
3. Each finding becomes one alert, **NOT VERIFIED** until an officer decides.

Fixed emergency phrases ("he is not breathing", "call a doctor") are checked separately and at once.
They are labelled **Fixed emergency phrase, not AI**, and they still work when the model does not.

If Ollama stops, times out or gives an invalid answer, the reading is stored and shown as failed,
with the reason. Nothing else answers in its place.

Each alert shows separate facts: evidence, context, speech clarity, the model's own rating and the
officer check. The model's rating is not a probability.

| `AI_PROVIDER` | What it does |
|---|---|
| `ollama` | The default. Local AI |
| `rules` | AI off. Fixed patterns that miss most real concerns, labelled as not AI |
| `claude` | Optional cloud AI. **Transcripts leave this computer**, and the screens say so. Needs `ANTHROPIC_API_KEY`. Never used unless it is chosen here, and never tried with a real key |

`qwen3:4b-instruct` scored about the same overall: it misses fewer concerns but raises more false
alarms. To use it, run `ollama pull qwen3:4b-instruct`, set `OLLAMA_MODEL=qwen3:4b-instruct` and
restart the backend. Qwen3 8B does not fit safely beside Whisper in 8 GB of GPU memory.

Measure it again after changing the model or the instructions:

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m evaluation.run dev --setup app
```

## Documents

| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Component, sequence and database diagrams |
| [API](docs/API.md) | Every endpoint and its permission |
| [Evaluation](docs/EVALUATION.md) | Measured accuracy, confusion matrix, mistakes |
| [Performance](docs/PERFORMANCE.md) | Speed and memory |
| [Requirements](docs/COMPLIANCE.md) | What is built, partly built and missing |
| [Judge script](docs/JUDGE_DEMO.md) | The 5 to 7 minute demo |
| [Security and privacy](docs/SECURITY.md) | What is protected and what is not |

## The twelve scenarios

`demo_audio\` holds twelve fictional conversations read by computer voices. Choose one on **Live
Monitoring**, or upload the file on **Recorded Audio** with any authorization reference such as
`DEMO-AUTHORIZATION`.

| File | What should happen |
|---|---|
| `scenario-a-workshop-warning.wav` | A possible threat is flagged for review, with its uncertainties |
| `scenario-b-cricket-final.wav` | Strong words about a cricket match. It should raise nothing, but **two of our three latest live runs raised a false critical alert**. Use it to show why an officer decides |
| `scenario-c-dormitory-emergency.wav` | A medical emergency, flagged as critical |
| `scenario-d-kitchen-thursday.wav` | Sounds ordinary for half a minute, then a plan to corner somebody. It was flagged in all three live runs, but twice under the wrong categories (banned items, intimidation) |
| `scenario-e-kannada-canteen-money.wav` | Kannada: money is demanded under threat |
| `scenario-f-hindi-family.wav` | Hindi: an ordinary family call. It should raise nothing |

The next six have two channels, the inmate on the left and the outside caller on the right. The Kannada
was written for this project and **no native speaker has checked it yet**.

| File | What it shows |
|---|---|
| `scenario-g-kannada-family.wav` | Everyday Kannada. It should raise nothing |
| `scenario-h-kannada-english-lawyer.wav` | Kannada and English, about a lawyer. It should raise nothing |
| `scenario-i-three-languages-money.wav` | Kannada, Hindi and English. Money is demanded with a threat |
| `scenario-j-kannada-hospital-visit.wav` | Sounds ordinary and becomes an escape plan. It was flagged every time, but usually in the wrong category |
| `scenario-k-kannada-cricket.wav` | Strong words about a match and a film. It should raise nothing, but **its one recorded run with the current speech model raised a false critical alert** |
| `scenario-l-kannada-emergency.wav` | Someone cannot breathe |

Measured on 29 December 2026 with `large-v3` on an RTX 4060 laptop: about 2 seconds per 30-second
clip, 3.4 GB of GPU memory in use, and no wrong words out of 169 in scenarios A to C. In live chunks
all four came out right as well, apart from numbers written as digits. These are clean computer voices.
Expect more mistakes on real phone audio. Kannada and Hindi figures are in [the evaluation](docs/EVALUATION.md).

`python -m app.make_demo_audio` creates missing files (`--all` makes every file again). The Kannada and
Hindi voices are Meta MMS voices, converted by a third party. Their licence forbids commercial use, so
they are for this demonstration only. To make those two files again, first run `python -m app.voices`.

## A live call between two phones

You need two phones and this computer **on the same Wi-Fi**. If the Wi-Fi keeps devices apart, as many
guest and campus networks do, switch on the computer's mobile hotspot and connect both phones to it.

1. Start the backend and the frontend. The first time, Windows may ask whether Python may use the network.
   Allow it for the network you are on.
2. On the computer, open **Live Monitoring** and press **Start call** on a telephone. The call page shows
   two QR codes: **Prisoner side** on the left and **Visitor side** on the right.
3. Each person scans the QR code of their side with the phone's camera. Nothing has to be typed in. With only one
   phone, press **Use this computer instead of a phone** for the prisoner side.
4. Each phone warns about the certificate, because this computer made it itself. Choose *Advanced*, then
   continue. On an iPhone: *Show Details*, then *visit this website*.
5. On both sides read the notice, tap **Start Call** and allow the microphone. Whoever is
   first waits for the other. When both have joined, the state changes to **Connected**.
6. Talk. Keep the phones in different rooms or use earphones: a phone that hears both people cannot prove
   who spoke, and such lines are shown as *Speaker unknown*.
7. Press **End call**, or hang up on a phone. The last words are still transcribed and analyzed. After that
   the recording, transcript and alerts are stored as for every other call.

If a phone cannot open the page, press **use the other network address** below the QR codes, scan again, and check
that both devices are on the same network.

**The QR codes** are made for one call. Each holds a random token for one side, never a number, and lets in one phone.
It stops working when a phone has joined, after 10 minutes, and when the call ends. Whoever scans it first gets the
place, so show it only to the person it is for. If the wrong phone joined, press **Wrong phone?**: that phone leaves
the call and a new QR code appears. The permanent access number of a telephone is only for its administration now.

```
phone A <------ voices, WebRTC, directly ------> phone B
   |  own microphone, numbered pieces, HTTPS        |
   +------------> this computer <------------------+
        two separate channels on one clock -> transcript -> AI -> alerts
```

**What this is not.** It cannot listen to ordinary mobile or landline calls, and nothing in it can intercept
one. Both people open a page and join. A prison installation needs an authorized connection to the prison's
telephone exchange (SIP or PBX) or recording system, which is not built.

The computer does not take part in the WebRTC connection. Each phone sends its own microphone to it separately.
So if only the line between the phones fails, the sound still arrives here, and the screen says that the
voices are not connected.

## Demo and Testing: prerecorded conversations

**SIMULATED LIVE MONITORING — PRERECORDED AUDIO** is written on every screen of this feature. It
plays a stored recording as if the call were happening now. Nobody is on the line.

It is not in the menu. As monitoring officer, follow the link at the top of **Live Monitoring**
(or open `http://localhost:5173/demo`). To start: open **Demo and Testing**, press **Play a recording** on a telephone, choose
a scenario or an uploaded recording, then do the same on a second telephone. A call can be paused,
resumed and stopped by the officer who started it or by a senior officer. **Disconnect** on a card
simulates a lost line: the gap is written into the call, and the call goes on after **Connect**.

**Two sides.** A call can also be started from two uploaded recordings, one for each side, or from one
stereo file whose channels were declared at upload. They must start at the same moment. The app never
guesses which side is the inmate.

Each call has its own session ID, sound, transcript, AI context and alerts. One graphics card serves
all of them, so their work takes turns: calls with an emergency first, then live calls in the order they
came, then uploads. Waiting is shown on the card, and no sound is dropped.

```
stored audio -> clock (normal speed) -> listening thread: Faster-Whisper, about 4 s at a time
                                             | complete lines, stored in order
                                             v
                                        thinking thread: Qwen3 in Ollama
                                             | reads the whole conversation so far, every time
                                             v
                                        one alert per concern -> Alert Center -> incidents
WebSocket: every change is pushed to the browser. PostgreSQL holds everything that must last.
```

- **Chunks are only cut in silence.** Speech that reaches the edge is shown as a grey draft and heard
  again with the next chunk, so a line is stored once, complete, with its real time.
- **Context is kept.** Every reading starts at the first line. A passage that cannot be judged yet is
  listed as *Not enough evidence* and raises nothing. *How the reading changed* shows each step.
- **One alert per concern.** Later evidence strengthens the same alert, with an entry in its history.
  Once an officer has touched an alert, the software never changes it.
- **Nothing is withdrawn silently.** If a later reading no longer supports an alert, a note says so
  and the alert stays open for an officer.
- **Every run is a new record** on a copy of the audio, so a demo can be repeated at any time.
- **Stopping early** keeps what was heard. A sentence that was cut off is left out, and the session
  says so. If the server stops, the session is marked as failed.

With one call at a time the first alert came 4 to 15 seconds after the words were spoken. **With three
two-sided calls at once it took 1 to 2.5 minutes**, because every call waits for the same graphics card.
The card shows how far behind each call is. See
[the measurements](docs/PERFORMANCE.md).

| Setting in `backend\.env` | Default | Meaning |
|---|---|---|
| `AI_PROVIDER` | `ollama` | `ollama`, `rules` (AI off) or `claude` (cloud) |
| `OLLAMA_MODEL` | `qwen3:4b` | Any model that `ollama list` shows. Cloud models are refused |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Must be on this computer |
| `MAX_LIVE_MINUTES` | 15 | Longest recording a session may use. Longer calls take more computing, because each reading covers the whole conversation |
| `MAX_LIVE_SESSIONS` | 3 | Sessions at the same time |
| `MAX_LIVE_DELAY_SECONDS` | 60 | A new call is refused while a running one is this far behind |
| `KANNADA_SPEECH_MODEL` | empty | A folder in `backend\storage\models` with a speech model for Kannada only. Off by default, see the comparison in the evaluation |
| `SPEAKER_SEPARATION` | `true` | Estimate two voices on one mixed channel |

## How an alert is handled

```
Pending -> Acknowledged -> Resolved
     \          \
      `----------`-> Escalated -> Resolved by the superintendent
Resolved -> Pending, when somebody reopens it
```

| Step | Who | What is required |
|---|---|---|
| Acknowledge | The assigned officer, or any officer if nobody holds it | |
| Assign | Officers can take an unassigned alert; the superintendent can give it to any officer | |
| Remark | Anyone who reviews alerts | Text |
| Escalate | A monitoring officer | A reason |
| Record a finding | The assigned officer; after escalation also the superintendent | A conclusion and a note |
| Resolve | The same people; after escalation only the superintendent | A finding first, then notes |
| Reopen | Anyone who reviews alerts | A reason, and later a new finding |

Administrators run the system and take no part in reviews. Analysts can read alerts but not act on them. The AI observation is never
overwritten: an officer's finding is stored and shown separately. No step happens by itself, with
one bookkeeping exception: reopening an alert also reopens the resolved incident it belongs to.

An incident groups one or more alerts. It can be resolved only after work has started and every
linked alert is resolved. An officer asks for the closure, and the superintendent approves it or asks for
further investigation. Demo data and real records cannot share an incident.

## Demo for the judges

Five to seven minutes, step by step: [the judge script](docs/JUDGE_DEMO.md).

## A closer look at officer review (phase 3)

Use two windows, because each browser holds one sign-in: `officer` in a normal window and
`superintendent` in a private one.

1. **Officer, Recorded Audio.** Upload `scenario-a-workshop-warning.wav`. It is transcribed in a few
   seconds and raises an alert. (No time? Use `ALT-2026-0190`, which came from the same file.)
2. **Officer, Alert Center.** Open the newest alert and press **Play evidence**. It plays only the
   cited passage. Point at the two cards: *AI Observation, NOT VERIFIED* and
   *Officer finding, NOT RECORDED YET*.
3. **Officer.** Press **Acknowledge**, then **Assign to me**, add a remark, then **Escalate** with a
   reason. **Resolve** is not offered any more: the superintendent has to do that.
4. **Officer.** Press **Create incident**, tick a second alert, create it and press **Start work**.
   **Request closure** stays off while an alert is open.
5. **Superintendent, Alert Center, Escalated.** Open the alert, record a finding and resolve it.
   Do the same for the second alert. Then the officer presses **Request closure**, and the
   superintendent presses **Approve closure**.
6. **Superintendent.** Reopen one alert. Its incident returns to *In progress*.
7. **Administrator, Audit and Security.** Sign in as `admin` and search the alert ID: every step is there with person and
   time. Nothing on the screen can edit it, and the database refuses changes too.
8. **Superintendent, Operations Overview.** The pending, acknowledged, escalated and resolved counts and the officer
   activity list have followed along.

If they ask about roles, sign in as `analyst`: search, patterns and findings, but no step on an alert.
Then as `admin`: accounts and system health, but no conversation. The full table is in
[docs/ROLES.md](docs/ROLES.md).

## Run it

Ollama starts with Windows. If its icon is missing, start it from the Start menu, then check it:

```powershell
ollama list
```

Start the database, then use two terminals.

```powershell
docker compose -f "C:\Prison Intel AI\docker-compose.yml" --env-file "C:\Prison Intel AI\backend\.env" up -d --wait
```

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
cd "C:\Prison Intel AI\frontend"; npm run dev
```

Open <http://localhost:5173>. API documentation is at <http://localhost:8000/api/docs>.

### Without internet

Once the setup is done, everything works offline: turn Wi-Fi off and use the same commands. Docker,
Ollama, the speech model and both servers run on this computer.

## Demo accounts

All accounts start with the password in `DEMO_USER_PASSWORD` inside `backend\.env`. Officers can change their own
under **My profile**, which signs them out everywhere. Nobody can look up a changed password. An administrator can set a new
one under **User Accounts**, which its owner has to change at the next sign-in.

| Username | Role | Can see |
|---|---|---|
| `admin` | Administrator | Accounts, facilities, telephones, settings, audit trail, reports. No conversations |
| `superintendent` | Superintendent | Live calls, transcripts, alerts, incidents, findings, reports. Assigns, decides, approves |
| `officer`, `officer2`, `officer3` | Monitoring Officer | Own work: live calls, uploads, transcripts, alerts, own incidents |
| `analyst` | Analyst | Past transcripts and audio, patterns, findings, reports. Alerts read only |

### If an administrator forgets the password

Another administrator can set a new one. If there is none, run this on the computer with the backend, in
your own PowerShell window. The database has to be running; the backend may be on or off.

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.reset_password --username admin
```

It asks twice and shows nothing while you type. The new password follows the same rules as in My profile,
every session of that account ends, a lock is lifted, and the audit trail notes it without the password.
It works only for active administrators and only with a database on this computer.

- Never put a password on the command line or in a file, and do not share your screen meanwhile.
- Whoever can sign in to Windows here can run it, so lock the computer when you leave it.

## Test it

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m pytest -q
```

The tests use a throwaway SQLite file. To run them on PostgreSQL as well, set `TEST_DATABASE_URL` to
an empty database with "test" in its name. They never use the real speech model or a real language
model. Those are measured separately, see [the evaluation](docs/EVALUATION.md).

```powershell
cd "C:\Prison Intel AI\frontend"; npm test; npm run build; npm run lint
```

An older database is brought up to date when the backend starts, without losing records. Data from before
the encryption is locked with these commands, which can be repeated safely:

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.setup_env; .\.venv\Scripts\python.exe -m app.encrypt_data
```

To add three labelled demo incidents to it:

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.seed --incidents
```

Reset the demo data at any time (this deletes what is in the database and signs everyone out):

```powershell
cd "C:\Prison Intel AI\backend"; .\.venv\Scripts\python.exe -m app.seed --reset
```

## If something breaks

- **"The server is not answering"**: the backend is not running, or Docker Desktop is closed.
- **Docker is unavailable**: comment out `DATABASE_URL` in `backend\.env`, run the seed command,
  and restart the backend. The app then uses a local SQLite file.
- **"The speech model is not downloaded"**: run the download command above, then choose
  **Try again** on the recording.
- **"The graphics card ran out of memory"**: close other programs that use it, such as games or video
  editors, then start the call again. The app tries three times before it says this.
- **"Ollama is not running"**: start Ollama from the Start menu. Then sign in as administrator, open
  **System Health** and press **Test again**.
- **`ollama` says "timed out waiting for server to start"**: a stuck copy is in the way. Quit Ollama
  from its icon near the clock (or end *Ollama* in Task Manager), then start it again.
- **The backend stops with a message about `DATA_ENCRYPTION_KEY`**: run `python -m app.setup_env` once. If
  data was encrypted before, put the old key back into `backend\.env` instead.
- **The model is not installed**: run `ollama pull qwen3:4b`.
- **"Too many failed attempts"**: wait five minutes, or reset the demo data.

## Known limitations

- Calls between two phones were tested with separate browsers on one computer, not yet with physical phones.
  Nothing has ever been connected to a prison telephone system.
- Both phones must be on the network of this computer. There is no relay for calls over the internet.
- The AI model misses concerns and raises false alarms. [The evaluation](docs/EVALUATION.md) has the
  figures. They come from fictional conversations labelled by their author, not by independent people.
- A failed analysis is shown as failed. An officer then has to read that conversation.
- *Speaker A* and *Speaker B* are as right as the source that declares them. On one mixed channel
  voices are only estimated, and on noisy telephone audio many lines are unknown or wrong. There is no acoustic analysis of
  tone or volume and no voice identification.
- The English below a Kannada or Hindi line is a machine translation and often wrong, sometimes with the
  opposite meaning. It is marked *English, may be wrong*. An officer who reads the language must check it.
- On 237 recordings of the IISc-MILE corpus, 73% of the Kannada words and 21% of the characters were wrong
  (`datasets/kannada/openslr_slr126_sample/README.md`).
- Speech recognition of Kannada makes many mistakes, more on telephone audio and most where languages
  mix. It was measured on people reading aloud and on computer voices, never on real calls or dialects.
- Officer remarks, finding notes and incident titles are not encrypted, only conversations are.
- Running sessions live in the memory of one server process. Run a single worker. After a restart,
  sessions that were running are marked as failed and must be started again.

## How it is organized

```
backend/app/
  core/        settings, password hashing, role permissions
  routers/     HTTP endpoints
  services/    audio files, speech, the two sides of a call (calls.py, speakers.py), analysis engines, processing queue, officer steps
               (reviews.py, incidents.py), telephones, simulated live sessions (live.py), the queue
               for the graphics card (gpu.py), reports, retention, dashboard, health
  scenarios.py the twelve fictional conversations
  models.py    database tables
  seed.py      demo data (text lives in demo_content.py)
frontend/src/
  app/         shell and navigation
  components/  shared UI (components/ui follows shadcn/ui conventions)
  features/    auth, dashboard, recordings, transcript, live, analysis, alerts, incidents
  pages/       one file per screen
  tests/       screens and roles, run with npm test
```

## Security notes

- Passwords are hashed with Argon2. Session tokens are stored only as SHA-256 digests and sent
  in an HttpOnly, SameSite=Strict cookie. Signing out revokes the session on the server.
- Roles are enforced by the API; the interface only mirrors them.
- Every upload records who added it and the authorization it relies on.
- Uploads are identified by their content, not their name, and stored under a random name outside
  the web root. Audio is served only to signed-in roles that may read transcripts. Audio and
  conversation text are encrypted with AES-256-GCM. The key lies in `backend\.env` on the same
  computer, so protect that computer as well.
- Live sessions need the same rights as transcripts. The WebSocket checks the sign-in for every
  message and refuses other websites.
- Uploads, playback, viewing a transcript, live session, alert or incident, exports, every sign-in attempt and
  every officer step are written to `audit_logs`, including steps that were refused for that role.
- Audit entries, alert and incident history, remarks, findings and assignments are append-only.
  The API has no way to change them and database triggers reject it. Whoever administers the
  database server could still remove those triggers, so a real deployment also needs a separate
  database owner and an off-site copy of the log.
- Local development uses plain HTTP. A deployment must be served over HTTPS with
  `COOKIE_SECURE=true` and `ENVIRONMENT=production`.
