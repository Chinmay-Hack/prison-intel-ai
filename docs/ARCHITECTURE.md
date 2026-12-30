# Architecture

This describes what is built today. Prison Intel AI is a prototype for one computer. Everything
runs locally: there is no cloud service and no connection to a telephone system.

## Components

```mermaid
flowchart TB
  subgraph UI["Presentation: React, TypeScript"]
    Pages["Dashboard, telephones, recordings, live monitoring, transcripts,<br/>AI Intelligence, alerts, incidents, audit trail"]
  end
  subgraph Phones["Two phones on the same network"]
    A["Prisoner side"] <-->|"voices, WebRTC"| B["Visitor side"]
  end
  subgraph API["API: FastAPI"]
    Door["phone_door: joining page, own HTTPS port"]
    Guard["Sign-in, permissions, origin check"]
    Rest["REST routers"]
    WS["Live WebSocket"]
  end
  subgraph Audio["Audio processing"]
    Files["audio_files: check, store, decode"]
    Speech["speech: Faster-Whisper"]
    Two["two_phone: joining, clock, one track per phone"]
    Live["live: monitoring in chunks"]
    Sides["calls: two channels, one conversation"]
    Voices["speakers: voices of a mixed channel, on the processor"]
    Pipe["pipeline: uploaded recordings"]
    Turn["gpu: fair queue for the graphics card"]
  end
  subgraph AI["Intelligence"]
    Analysis["analysis: choose engine, check answer"]
    Context["context: long conversations"]
    Evidence["evidence: verify quotes"]
    Safeguard["safeguard: fixed emergency phrases, not AI"]
    Ollama["Ollama on localhost: Qwen3"]
  end
  subgraph Decide["Decision support"]
    Concerns["concerns: one alert per concern"]
    Reviews["reviews: acknowledge, assign, finding"]
    Incidents["incidents"]
  end
  subgraph Data["Data"]
    DB[("PostgreSQL")]
    Store[("Audio folder")]
  end
  Pages --> Guard --> Rest & WS
  A & B -->|"own microphone, HTTPS"| Door --> Two --> Live
  Rest --> Pipe & Live & Reviews & Incidents
  WS --> Live
  Speech & Ollama --> Turn
  Pipe & Live --> Sides --> Voices
  Pipe & Live --> Files & Speech & Analysis & Safeguard
  Analysis --> Context & Ollama
  Ollama --> Evidence --> Analysis
  Analysis & Safeguard --> Concerns
  Files -->|encrypted| Store
  Concerns & Reviews & Incidents --> DB
```

| Layer | Where |
|---|---|
| Presentation | `frontend/src/pages`, `frontend/src/features` |
| API | `backend/app/routers`, `schemas.py`, `deps.py` |
| Audio processing | `services/audio_files.py`, `speech.py`, `calls.py`, `speakers.py`, `pipeline.py`, `live.py`, `two_phone.py` |
| Joining by phone | `services/phone_door.py`, `routers/phone.py`, `services/access_numbers.py`, `app/phone_page` |
| Shared resources | `services/gpu.py` (queue), `load.py` (delay, memory) |
| Intelligence | `services/analysis/` |
| Decision support | `services/concerns.py`, `reviews.py`, `incidents.py` |
| Data | `models.py`, `db.py`, `migrations.py`, `backend/storage` |
| Security | `core/security.py`, `core/permissions.py` (role), `services/scope.py` (facility), `services/audit.py` |

## A call between two phones

- **Joining.** The page of a call shows two QR codes (`core/qr.py`), one for each side. Each holds a random token for
  this call and this side. It stands after the `#`, so it is in no server log. The first phone that uses it gets a
  key and that side, which decides who is Speaker A or B. Then the token is deleted. Nothing is typed in.
- **Voices** go directly between the phones with WebRTC. The backend only passes on the messages that set up
  this connection. No outside server is used, so both phones must be on one network.
- **Transcription** uses a second path: each phone sends its own microphone to the backend, in numbered pieces
  of a quarter second or more, repeated until confirmed. A short network failure therefore costs no sound.
  Reason for the second path: receiving WebRTC in the backend would need one more library.
- **One clock.** The call runs on the backend's clock. Each phone measures its distance to it and stamps every
  piece, so both channels fit together. Gaps stay silent, are counted and are written into the recording.
- **From there on** it is the same monitor as for prerecorded audio: `PhoneMonitor` only replaces the source.
- **Same room.** If both phones hear the same voice, the line goes to the clearly louder one, or to *unknown*.
- **Crash.** Sound is saved encrypted every 10 seconds, and the recording is put together at the next start.

## From sound to officer, during a prerecorded call

```mermaid
sequenceDiagram
  participant O as Officer
  participant L as Live monitor
  participant W as Faster-Whisper
  participant S as Emergency phrases
  participant Q as Qwen3 in Ollama
  participant D as Database
  O->>L: Start with prerecorded audio
  loop about every 4 seconds of audio
    L->>W: Audio since the last pause
    W-->>L: Lines with times
    L->>D: Store complete lines
    L->>S: Check at once
    S-->>D: Alert, if a phrase was heard
    L-->>O: New lines over the WebSocket
  end
  loop whenever there are new lines and the model is free
    L->>Q: Whole conversation so far
    Q-->>L: JSON with quotes
    L->>L: Check format, find every quote in the transcript
    L->>D: New alert, or more evidence for an existing one
    L-->>O: Alert, NOT VERIFIED
  end
  Note over L,Q: If the model fails, the reading is stored as failed. Nothing replaces it.
  O->>D: Listen, record a finding, open an incident
```

Decisions worth knowing:

- **One call, two sides.** A call is one session with one or two channels. With two, each channel is
  transcribed by itself and the *source* says which one is the prison side. It is never guessed from
  who speaks first. Finished lines wait until the other channel has been heard up to the same moment,
  then both are stored in spoken order, so a stored line never moves.
- **One mixed channel.** Voices are only estimated, by two small models (pyannote segmentation 3.0,
  WeSpeaker ResNet34). They get anonymous labels, *Speaker 1* and *Speaker 2*, and nothing is labelled
  until two voices have really been told apart: everything else is *Speaker unknown*. Voice
  measurements stay in memory and end with the call. They are not compared between calls.
- **Languages.** Unless one is chosen, the language is detected for each stretch of speech between
  pauses, not once per call. Whisper still writes one language per stretch, so a foreign word inside a
  Kannada sentence is usually written in Kannada letters.
- **Every piece of audio is recorded** in `audio_segments`, from second 0 to the end without a gap, with
  the number of lines it gave. That is how a test proves that no sound was dropped.
- **Too busy means no new call.** When a running call is more than a minute behind, a new one is refused
  with the reason. Running calls keep all their audio.
- **Two threads per call.** Transcription never waits for the language model.
- **Every call is separate.** Session, sound, transcript, AI context, language and alerts belong to one
  monitor object, and a telephone can have one call at a time. The only thing calls share is the queue
  for the graphics card (`services/gpu.py`): emergencies first, then live calls in order, then uploads.
- **A second look.** Before an alert is raised, the model is asked once more about each marked passage. A
  finding is dropped only when the talk is not real (a game, a film, a joke) and the model also says it
  is harmless. If this question fails, every finding stays.
- **Kannada and Hindi sound** is cut at pauses into pieces of at most 12 seconds. Whisper stops without a
  word after a fixed amount of text, and Kannada uses that up quickly.
- **Encryption** happens in `core/crypto.py`. Columns and files carry a mark, so older plain data can still
  be read until `python -m app.encrypt_data` has locked it. Search decrypts in memory.
- **The whole conversation is read each time**, so harmless lines can add up to a concern. The
  transcript comes first in the request and only grows, so Ollama reuses what it already read.
- **Long conversations** are read in overlapping parts. Each part starts with a summary of the
  earlier ones.
- **The model never sets a time.** It quotes a line. The server finds the quote in the stored
  transcript and takes the times from there. A quote that was never said is thrown away.
- **An alert under review is never rewritten.** Before that, new evidence is added to it and the
  change is written to its history.
- **Every change of assessment is kept.** Each reading of a call that sees a passage differently (listed as
  unclear, reported, another category, other lines, read as harmless, no longer mentioned) adds a row to
  `alert_assessments`. This also happens for alerts under review, which themselves stay as they were.

## Indirect talk

The model reads the whole call each time, both sides in order, in the original words. For each passage it
names what points to a hidden meaning, or nothing: a word that seems to stand for something else, an
arrangement that does not fit its purpose, an expression that comes back and becomes clearer, a
contradiction within the call, tasks being divided up, pressure in polite words. It also says when it is
not sure that it understood the wording, and the officer sees that. There is no list of code words.

Before an alert is raised, a second look asks for the most ordinary explanation of the passage and whether
it fits everything that was said, prices, amounts, hiding places and purposes included. If it fits, or if
the model itself calls the talk routine or permitted, talk about a prohibited item stays an *AI observation*
with the reason. This counts only for prohibited items, where an ordinary thing can be meant. Threats, attacks,
pressure, abuse, escape and possible emergencies become an alert, and an open threat does not wait for the end of the call.

| Shown to the officer | Means |
|---|---|
| AI observation | The AI noticed a passage and found the evidence too thin. No alert |
| Requires officer review | An alert without a conclusion of an officer. Closing or acknowledging it does not change this |
| Officer verified | An officer listened and confirmed the concern |
| Not substantiated | An officer listened and did not confirm it |

**Earlier calls of the same telephone** are compared only when an officer asks for it on an alert, within the
officer's facilities, and each time is logged. It is a plain comparison of unusual words, done without AI.
The AI model is not given earlier calls on purpose: prison telephones are shared, and an earlier suspicion
about one caller must not colour the reading of the next one.

## Data

```mermaid
erDiagram
  roles ||--o{ users : has
  users }o--o{ facilities : "is limited to"
  facilities |o--o{ recordings : "is where"
  users ||--o{ analyst_findings : "sends or receives"
  users ||--o{ user_sessions : "signs in"
  facilities ||--o{ telephones : has
  recordings ||--|{ speaker_channels : "has one or two"
  recordings ||--o{ audio_segments : "was heard in"
  telephones ||--o{ live_feed_sessions : carries
  telephones ||--o{ recordings : "was used for"
  live_feed_sessions ||--o| recordings : writes
  recordings ||--o{ transcript_segments : contains
  recordings ||--o{ conversation_analyses : "is read as"
  recordings ||--o{ alerts : raises
  alerts ||--o{ incident_actions : "has history"
  alerts ||--o{ officer_findings : "is judged in"
  alerts ||--o{ officer_remarks : has
  alerts ||--o{ alert_assignments : has
  alerts ||--o{ alert_assessments : "was seen as"
  users ||--o{ alert_reads : "has seen"
  alerts ||--o{ alert_reads : "seen by"
  incidents |o--o{ alerts : groups
  incidents ||--o{ incident_events : "has history"
  incidents }o--o{ users : "is handled by"
  users ||--o{ audit_logs : causes
  model_evaluations {
    string dataset
    string engine
    string prompt_version
    json metrics
  }
  conversation_analyses {
    string engine
    string status
    string prompt_version
    json findings
    json details
  }
  alerts {
    string category
    string priority
    string evidence
    json evidence_lines
    json context_lines
    string analysis_engine
    string prompt_version
    datetime analyzed_at
    float model_confidence
    float transcription_clarity
    string context_completeness
    string verdict
  }
```

Changes to an existing database run once, in order, from `migrations.py`, and are noted in
`schema_migrations`. New columns and tables are added at start. Nothing is removed.

`audit_logs`, `incident_actions`, `incident_events`, `officer_findings`, `officer_remarks`,
`alert_assignments` and `alert_assessments` are append-only: the database itself refuses changes and deletions. A
`notifications` table also exists but nothing uses it yet.

An alert holds five separate facts about reliability (evidence, context, speech clarity, the
model's own rating, officer check). They are never combined into one score.
