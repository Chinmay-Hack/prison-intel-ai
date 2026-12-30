# PRISON INTEL AI: Project Overview

*Intelligent voice. Contextual awareness. Safer prisons.*

Karnataka District Innovation Hackathon 2026, problem PS-07. Written on 30 December 2026 from the current source code, the live database and the stored test results.

> **Three things to know first**
> - It is a working prototype on one laptop. Two phones on the same Wi-Fi can join a real call. Each side scans its own QR code on the officer's call page and taps Start Call. This was tested with separate browsers on the laptop, **not yet with two physical phones**. No prison telephone is connected, and ordinary mobile calls cannot be intercepted.
> - An AI alert is **a request for an officer to listen**. It is not proof of guilt.
> - Kannada works from sound to alert, but the transcripts contain many mistakes. An officer must check the original audio.

## 1. Project introduction

**The problem.** Prisoners speak to family and others on inmate telephones. Some calls contain threats, pressure, escape plans or a cry for help. Officers cannot listen to every call, so an important one may be noticed too late or never.

**Our solution.** The system turns authorized calls into text, reads each conversation as a whole, and points officers to the few passages that may need attention. The officer listens and decides.

**Why Karnataka prisons need it**
- Callers speak Kannada and often mix in Hindi and English. Tools built mainly for English do not fit.
- Single words mislead. "We will kill them" may be about a cricket match, and a quiet sentence may be a threat. Context matters.
- Prison conversations are sensitive, so the analysis should stay on the prison's own computer.
- Decisions need a clear record of who did what and when.

## 2. How the system works

### From sound to officer

1. **Audio arrives.** This is a call between two phones that joined with a number, a prerecorded demonstration or an uploaded recording. The telephone must be active and have a recorded authorization.
2. **It is cut into short pieces.** During a live call, new sound is taken about every 4 seconds.
3. **Speech becomes text.** The language is detected, the original words are kept, and an English translation is added, marked "may be wrong".
4. **The AI reads the conversation so far**, not just the latest sentence.
5. **The evidence is checked.** An alert must quote words that are really in the transcript.
6. **An alert appears** with telephone, call, time, quoted words and priority. It starts as not verified.
7. **An officer listens, decides and records a finding.** Every step is logged.

### One call, two people

Each call takes place on **one inmate telephone station** and has **two participants**:

| Side | Who is there |
|---|---|
| **Speaker A, prisoner side** | The person using the inmate telephone |
| **Speaker B, visitor side** | The family member or other person at the far end |

The two people are the two ends of one call. They are not two telephone stations. A station ID such as `PHONE-001` names a telephone, never a person.

### How both voices are kept apart

- **Separate channels (best).** Each side has its own sound channel. Each is transcribed separately, then both are joined into one conversation in time order, with a side and a time on every line.
- **One mixed channel.** The system estimates *Speaker 1* and *Speaker 2* and writes *Speaker unknown* when unsure. This is much weaker.

The system never identifies a person by voice.

### Several calls at once

Each call has its own transcript, AI context, alerts and live connection. All calls share one speech model and one AI model on a single graphics card, so **their processing takes turns**. Sound waits in a queue and is not dropped. Possible emergencies go first. The screen shows the queue and the delay.

## 3. Technology stack

| Part | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, Recharts, WaveSurfer |
| Backend | Python 3.11, FastAPI, SQLAlchemy |
| Database | PostgreSQL 16 in Docker, reachable only from the same computer |
| Speech recognition | Whisper large-v3 through Faster-Whisper, on the graphics card |
| Telling two voices apart | sherpa-onnx, for mixed channels only |
| AI analysis | Qwen3 4B, run locally by Ollama |
| Audio | WAV, MP3, M4A, OGG, FLAC, WebM and AAC, one or two channels |
| Live updates | WebSockets |
| Security | Argon2 password hashing, AES-256-GCM encryption |
| Test computer | Windows 11 laptop, RTX 4060 (8 GB), 24 GB memory |

An optional cloud AI connection exists in the code. It is **off**, and the project does not need it.

## 4. Main features

| Feature | What it does |
|---|---|
| **Telephone stations** | Add one, several or a numbered series. IDs can be automatic. Edit, activate, deactivate and search. Stations belong to facilities and blocks |
| **Two-party monitoring** | Shows both sides of each call, with sound activity and text |
| **Transcription** | Kannada, Hindi and English. The original text is shown first |
| **Live transcript** | Side or speaker label and time on each line |
| **AI analysis** | Seven categories: threats, abusive language, intimidation or coercion, planned violence, escape discussion, prohibited activity, emergency or distress |
| **Alert Center** | Filters by telephone, category, priority and status. Plays the exact passage |
| **Dashboards** | A different one for each role: system, operations, daily monitoring, analysis |
| **Officer review** | Acknowledge, assign, remark, record a finding, escalate, resolve or reopen |
| **Incidents and reports** | Group alerts from several telephones. Export CSV or print, without conversation text |
| **Security** | Four separate roles enforced by the server, each account limited to its facilities. Administrators run the system but read no conversations. Closing an incident takes an officer and the superintendent. Audio and transcripts are encrypted. Audit history cannot be edited in the app |

## 5. What makes the project different

- **Local AI.** Speech recognition and analysis run on the laptop, with no paid cloud service required.
- **Kannada first.** The original Kannada stays visible, and we measured Kannada quality instead of assuming it.
- **Context, not keywords.** The AI reads the conversation as a whole.
- **Calls and sides stay separate.** In our stored live tests, no words crossed from one call to another.
- **Evidence with every alert.** The officer can play the exact passage.
- **Open about mistakes.** Errors, false alarms and delays are published.

## 6. Current implementation status

### What works and what does not

| Status | Features |
|---|---|
| **Working** (with computer voices) | Real-time calls between two joined browsers, telephones and facilities, two-sided calls on separate channels, several calls with a shared queue, live transcript, alerts with evidence playback, dashboards for each role, officer review, incidents, analyst findings, reports, account management, encryption, audit log |
| **Partly working** | Kannada and Hindi accuracy, language mixing, choosing the right category, avoiding false alarms |
| **Experimental** | Separating two voices on one mixed channel. A separate Kannada speech model was tested but is **switched off** |
| **Not implemented** | Real telephone connection (SIP, PBX or recording system), second sign-in factor, checks by Kannada or Hindi native speakers, tests with physical phones, tests on real prison calls |

**Software tests:** 467 backend and 113 frontend tests pass. They check that the software behaves correctly, not that the AI is accurate.

### Calls between two phones

One run each, with computer voices fed into two browsers. For one call, transcript lines came about 19 seconds (median) after the words, at most 30, and alerts after 31 and 50 seconds. One of those two alerts was a false alarm on a harmless lawyer call. With three calls the medians were 28 to 62 seconds and alerts came after 28 to 107 seconds.

### Prerecorded calls at the same time

The app allows **3 live calls** by default. "Alert delay" is the time from the relevant words to the alert.

| Test | Result | Alert delay |
|---|---|---|
| 2 two-sided calls | Completed on the real app, one run | Not measured from the words. Alerts came about 80 s and 130 s after the calls **started** |
| 3 two-sided calls | Completed, two runs | 63 to 106 s for real concerns. One false alert came after 156 s |
| 4 two-sided calls | Completed, one run with the limit raised | 60 to 135 s |
| 5 calls on one mixed channel | Completed, one run with the limit raised | 20 to 79 s |

These were short calls of 21 to 43 seconds. Longer calls at the same time have not been measured. Queued processing is not the same as simultaneous AI processing.

### Speech recognition (Whisper large-v3, in use now)

Lower is better. *Word errors* counts wrong words. *Character errors* counts wrong letters, which is fairer for Kannada because one wrong letter makes a long word count as wrong.

| Test audio | Word errors | Character errors |
|---|---|---|
| English, computer voice (4 calls) | 1% | 1% |
| Hindi, computer voice (1 call) | 42% | 13% |
| Everyday Kannada, computer voice (50 sentences) | 62% | 16% |
| Kannada read aloud by people, clean (60) | 68% | 16% |
| Another corpus, IISc-MILE (OpenSLR SLR126), read aloud (237) | 73% | 21% |
| The same, with telephone sound and noise (60) | 78% | 24% |
| Kannada and English mixed (4) | 90% | 59% |
| Kannada and Hindi mixed (3) | 93% | 60% |
| All three mixed (3) | 94% | 59% |

**Kannada transcripts are a guide, not a reliable written record. Mixed-language speech is weak.** A smaller Kannada model made about half as many errors on everyday Kannada (30% of words, 8% of characters). The team chose to stay with large-v3 for now.

### AI analysis

Tested on typed, fictional two-sided calls that were not used for tuning, in Kannada, English and mixed languages. There were 24 calls: 15 with a concern, 8 harmless and 1 left out because its label was ambiguous:

| Measure | First scoring | Repeat with the wording now in use |
|---|---|---|
| Real concerns flagged | 14 of 15 | 13 of 15 |
| Flagged in the right category | 12 of 15 | 11 of 15 |
| Harmless calls wrongly flagged | 3 of 8 | 1 of 8 |

The same AI assistant that helped build the project wrote these conversations and their labels, and nobody independent has checked them. Typed text also avoids speech errors, so **expect worse results on real calls**.

**Indirect and coded talk** was tested separately on 36 more fictional calls, in Kannada and mixed with English or Hindi, 18 of them with a concern. The instructions were not tuned on them:

| Measure | Before | Now |
|---|---|---|
| Real concerns flagged | 12 of 18 | 17 of 18 |
| Flagged in the right category | 8 of 18 | 10 of 18 |
| Harmless calls wrongly flagged | 8 of 18 | 6 of 18 |

One in three harmless calls is still flagged, and the category is often wrong. No Kannada speaker has reviewed these calls yet. `docs/kannada_review_sheet.csv` is ready for that.

### Important limitations

- **False alarms.** Jokes and sports talk can be flagged. Our harmless cricket demo raised a false critical alert in its one recorded run with the current speech model.
- **Wrong category.** The escape demo was always flagged, but often as planned violence or an emergency. In its one run with the instructions now in use it was an emergency.
- **Missed concerns.** No alert does not mean a call is safe.
- **Translation.** The English text can be wrong, or even reverse the meaning.
- **Mixed channels.** 35 to 62% of speech was left as *unknown*. With telephone noise, 22% was given to the wrong voice.
- **Security is at prototype level.** The encryption key is on the same computer, officer notes are not encrypted, and there is no HTTPS yet.

## 7. Hackathon demonstration

### The plan: two calls at once

| Station | Call | What it shows |
|---|---|---|
| `PHONE-001` | **Hospital visit** (Kannada, 43 s) | An ordinary-sounding call that becomes an escape plan |
| `PHONE-003` | **Call for help** (Kannada, 32 s) | A medical emergency |

Each is a separate call with its own prison side and outside caller, so there are **two stations, two calls and four voices**.

### What judges will see

1. A new telephone added on the spot, with an automatic ID.
2. Both calls started, with a card each.
3. Kannada text appearing on the correct side, with English below it.
4. The queue and delay shown openly while the calls take turns.
5. Alerts appearing. In our run the emergency came first, after about 80 seconds.
6. An officer opening an alert, playing the passage, recording a finding and creating an incident.
7. The same actions in the audit log.

The AI may choose the wrong category for the first call. That is a chance to show why the officer decides.

### Prerecorded calls and real telephones

Under **Demo and Testing** the app plays fictional recordings with **computer-made voices** at normal speed, as if the calls were happening now. The screen labels them as simulated. The transcription and AI analysis are real and run during the demo.

A real installation would need:
- written legal approval, and notice to the people being recorded
- access to the prison's telephone exchange or recording system, and a connector built for it
- both sides delivered on separate channels, if possible
- stronger hardware, secure networking and a security review
- a supervised trial before anyone relies on it

## 8. Future improvements

In order of importance:

1. **Test on real speech:** consented recordings, local dialects and native-speaker checks.
2. **Improve Kannada and mixed-language transcription.**
3. **Reduce false alarms and wrong categories**, using labels from independent reviewers.
4. **Connect to an authorized telephone or recording system.**
5. **Shorten the delay** with stronger or additional graphics cards.
6. **Strengthen security:** HTTPS, separate key storage, second sign-in factor, account management and an off-site audit copy.
7. **Agree on operating rules** for who may listen, how long data is kept and how mistakes are corrected.

## 9. Short pitch

### 30 seconds

> "Prison officers cannot listen to every inmate telephone call, and one missed call can hide a threat or a cry for help. Prison Intel AI turns calls into text, Kannada first, reads the whole conversation, and shows an officer the exact words that may matter. It keeps the prison side and the outside caller apart, and its AI runs on this laptop, with no paid cloud service. The AI never decides guilt. It asks a person to listen. Intelligent voice. Contextual awareness. Safer prisons."

### 2 minutes

> "Every day, prisoners speak to their families on inmate telephones. Most calls are ordinary. A few contain a threat, an escape plan, or someone who needs a doctor. Officers cannot listen to them all.
>
> Prison Intel AI helps them find those few. Each call has two people: someone on the prison side, and an outside caller. We take the sound of each side, turn it into text, and place both in one conversation, with the time of every line. Kannada comes first, and Hindi and English are supported too.
>
> Then a local AI reads the whole conversation. This matters, because 'we will destroy them' can be about cricket, while a polite sentence can be a threat. If something may be wrong, an alert appears on one dashboard with the telephone, the time and the exact words. The officer presses play, listens, and decides. Every step is recorded.
>
> You will see two calls at the same time. They are simulations with fictional recordings, not real prison lines. But the transcription and the AI are really running, here on this laptop, without a paid cloud service.
>
> We also want to be honest. Kannada transcription still makes many mistakes. In our typed tests the AI flagged 13 of 15 concerns, but also 1 of 8 harmless calls, and on a harder set of coded talk 6 of 18. That is why an alert is never proof, and why an officer always has the final word.
>
> Next, we need consented real recordings, Kannada reviewers, and an authorized link to a telephone system. Our goal is not to replace officers. It is to help them hear what matters, in time."

---

**Sources:** `backend/app`, `frontend/src`, `backend/evaluation/results`, [docs/EVALUATION.md](docs/EVALUATION.md), [docs/PERFORMANCE.md](docs/PERFORMANCE.md) and [docs/SECURITY.md](docs/SECURITY.md).
