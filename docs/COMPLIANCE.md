# Requirements and what is built

Four states: **Implemented**, **Partly**, **Missing**, **Needs real infrastructure**. The figures are in
[EVALUATION.md](EVALUATION.md) and [PERFORMANCE.md](PERFORMANCE.md).

| Requirement | State | Notes |
|---|---|---|
| Register one telephone, several, or a numbered series of up to 200 | Implemented | Saved together or not at all |
| Unique station IDs, duplicates refused | Implemented | Also refused by the database itself |
| All fields: ID, name, prison, block, number, location, description, status, feed, authorization | Implemented | |
| Facilities, each with its own telephones, renamed in one place | Implemented | |
| Station ID chosen by the system | Implemented | Or typed in |
| Edit, activate, deactivate, search, filter, call history per telephone | Implemented | Administrator and superintendent only |
| Several calls at the same time, each kept apart | Implemented | One graphics card, so the work takes turns. The screen shows the wait |
| No sound dropped when the computer is busy | Implemented | Sound waits in a queue. Emergencies go first |
| Start Call, each side scans its own QR code and taps Start Call, and both talk | Implemented | Tested with separate browsers on one computer. Physical phones: to be tried |
| Lost line during a call | Implemented | A phone may be gone for a minute and come back. Its sound is sent later. For prerecorded audio: *Disconnect* |
| Interception of ordinary mobile calls | Not possible | On purpose. A prison needs an authorized SIP, PBX or recording connection, which is not built |
| Alert Center for all telephones, with filters | Implemented | Telephone, block, active call, category, priority, status |
| Notification of new alerts on every page | Implemented | High and critical: pop-up and sound. All others: counter of unread alerts beside Alert Center, kept for each user. The app must be open in a browser. No e-mail or SMS |
| Evidence with exact times, playback of the passage, officer steps | Implemented | |
| Recorded audio linked to a telephone, choice of language | Implemented | |
| Local AI only | Implemented | Ollama with Qwen3 4B, Faster-Whisper large-v3 |
| Seven categories, judged in context | Partly | Works, but below the targets. See the mistakes in the evaluation |
| Indirect and coded talk, judged from the whole call | Partly | With the reason, its history and the review status. Measured on fictional calls that no Kannada speaker has reviewed yet. See the evaluation |
| Earlier calls of the same telephone | Implemented | On request, within the officer's facilities, logged. Compares words and links no people |
| Harmless language never becomes a *confirmed* threat | Implemented | Only an officer can confirm. The AI does raise false alarms for review |
| Kannada, Hindi, English | Partly | All three run from sound to alert. Tested with computer voices and typed text only |
| Languages mixed in one call | Partly | Detected per stretch of speech. Measured with computer voices, see the evaluation. Mixing inside a sentence is weak |
| Two sides of a call on separate channels | Implemented | One shared conversation, each line with its side |
| Two people on one mixed channel | Partly | Anonymous labels, *Speaker unknown* when unsure. Weak on noisy telephone audio |
| Queue, delay and memory shown | Implemented | Live Monitoring |
| No new call when the computer cannot keep up | Implemented | Refused with the reason |
| Kannada checked by native speakers, consented real calls | Missing | Only you can arrange this |
| Dashboard for telephones, calls, alerts, incidents, officers | Implemented | |
| Live telephone cards, transcript, alert timeline, WebSocket | Implemented | |
| Demo with labelled prerecorded calls, apart from real ones | Implemented | PHONE-001 to PHONE-005, twelve recordings, six of them with two channels |
| Evaluation on conversations not used for tuning | Implemented | |
| Labels checked by independent people | Missing | Needs two reviewers, and native speakers for Kannada and Hindi |
| Four separate roles, limits by facility, protected endpoints, audit trail that cannot be edited | Implemented | [ROLES.md](ROLES.md) |
| Encrypted audio and conversation text | Implemented | Officer notes and titles are not encrypted |
| Retention time and automatic deletion | Implemented | Off until an administrator switches it on |
| Separate database user with fewer rights | Missing | |
| Account management screen, password change and reset | Implemented | |
| Second sign-in factor | Missing | |
| Incidents with alerts from several telephones | Implemented | Each alert keeps its telephone and call |
| Reports by telephone, block, category, officer, incident, with export | Implemented | CSV and print. No conversation text in them |
| SIP, PBX or recording-system input | Needs real infrastructure | The source can be noted for a telephone. Nothing is connected and calls on it are refused |
| Audio from real prison telephones | Needs real infrastructure | Telephone exchange access, legal approval and notice to the people recorded |
| HTTPS, separate key storage, off-site audit copy | Needs real infrastructure | |
| Many telephones at the same time | Needs real infrastructure | More or larger graphics cards |

Left out on purpose: voice identification, lie or emotion detection, risk scores for people, automatic
discipline.
