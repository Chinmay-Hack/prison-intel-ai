# Security and privacy

An honest list for a prototype that runs on one computer. It is not ready for real prison data.

## In place

| Area | What the system does |
|---|---|
| Local AI | Only a local Ollama address is accepted, Ollama cloud models are refused, and proxy settings are ignored. An API key alone changes nothing. If somebody sets `AI_PROVIDER=claude`, the app says that transcripts leave the computer. |
| Officer profiles | Officers change only their own photo, name, designation, email and phone. Username and role cannot be changed there. Photo, email and phone are encrypted. The audit trail keeps the old and new name, and says which other details changed without their content. A name another officer uses is refused. |
| Failure | A failed analysis is stored and shown as failed. No other engine takes over. |
| Sign-in | Argon2 password hashes, random session tokens stored only as hashes, time limits, a lock after repeated failures. |
| Changing a password | Officers change only their own, and must give the current one. Wrong attempts count toward the sign-in lock. New passwords need 12 characters, a capital and a small letter, a number and a symbol, without names or common words. All sessions of the account end. The audit trail notes successful and refused changes, never a password. |
| Access | The server checks a named permission on every request. Four roles with separate work, and each account limited to its facilities: see [ROLES.md](ROLES.md). Records outside them answer "not found". Refused requests are in the audit trail. |
| Accounts | Only administrators create, change or switch off accounts, and never their own. A new role, facility list or password ends all sessions. A password set by an administrator must be changed at the first sign-in. The last active administrator cannot be removed. |
| Forgotten administrator password | `python -m app.reset_password --username NAME`, only on the computer with the backend and a local database. Hidden prompt, same password rules and hashing, all sessions end, audited. No address of the API leads to it. |
| Browser | HttpOnly cookies, origin checks on changes and on the WebSocket, no caching of API answers. |
| Uploads | File type decided from the content, size and length limits, server-made file names, no download by web address. |
| Encryption | Audio files, transcripts, translations, analyses and quoted evidence are encrypted with AES-256-GCM before they reach the disk or the database. The backend refuses to start without the key. |
| Telephones | Only an active telephone with a recorded authorization can be monitored. SIP, PBX and recording systems can be noted as planned, and a call on them is refused. Its ID names a station, never a person. |
| Joining a call | The officer who controls the call sees two QR codes, one for each side. Each holds a random 128-bit token for one call and one side, never a telephone number. The backend checks it. It lets in one phone and is deleted when that phone joins or the call ends, and refused after 10 minutes. Every refusal has the same words. After 20 wrong attempts in a minute a phone has to wait. Scans, joins and refusals are in the audit log without the token. Nothing else is asked, so whoever scans a QR code first gets the place: the officer must show it only to the right person, sees when a phone has joined, and can remove it. Keys are kept as hashes and only as long as the call runs. |
| Access numbers | The permanent number of a telephone, for its administration. It cannot be used to join a call. Encrypted in the database, found by a keyed digest. Only administrators and the officers who start calls see it. |
| Guessing numbers | Five wrong numbers a minute from one phone, sixty from all together. Started calls, joining, refused attempts, reopened places, ends and new numbers are in the audit log, never with the number. |
| Alert pop-ups | They name the category, telephone and alert, never what was said. Only officers and superintendents get them, for their own facilities. While the page is in the background, asking for new alerts does not count as activity, so the sign-out after inactivity still works. |
| Phone network port | Port 8443 is the only part that other devices can reach. It serves the joining page and nothing of the officers' app. HTTPS with a certificate made on this computer, its key encrypted. Voices between the phones are encrypted by WebRTC (DTLS-SRTP). |
| Notice | Both people read, in Kannada, Hindi and English, that the call is recorded and analyzed before they tap Start Call. Nothing is recorded before both have joined. |
| Speakers | *Speaker A* and *Speaker B* come from how the phone joined or from the channel the source declares. Voices of a mixed channel are compared only within that call and only in memory. No voiceprint is stored. |
| Call isolation | Each call has its own monitor, transcript, context and WebSocket. Tests and live runs check that no words or alerts cross over. |
| Deletion | An administrator can switch on automatic deletion after 30 to 3650 days. Open alerts and incidents are never touched, and each run is logged. It is off at first. |
| Evidence | A SHA-256 of each file is stored at upload. Audio is served only through a checked and logged endpoint. |
| History | Audit trail, officer history and the history of AI assessments are append-only in the database. The assessment rows hold no conversation text, so the retention policy can still delete everything that was said. |
| Earlier calls | Comparing an alert with earlier calls of the same telephone needs the permission to read conversations, stays within the officer's facilities and is logged with the calls that were shown. It links calls, never people. |
| Prompt attacks | Transcript text is marked as speech, never as instructions. The model has no tools and can only fill a fixed form, which is checked. |
| Human decision | Every alert needs an officer. The advice text is fixed by us, so the model cannot suggest punishment. |

## Not in place

| Gap | What to do before real use |
|---|---|
| **The encryption key lies on the same computer** | It protects a copied database or disk file, not a stolen running computer. Turn on BitLocker and keep the key in a key service. |
| **Officer remarks, finding notes and incident titles are not encrypted** | They sit in protected, append-only history. Encrypt the whole disk. |
| **The app signs in to the database as its owner** | Create a separate user without the right to change tables or triggers. |
| **Old backups are readable** | `backend/storage/backups` holds copies from before the encryption. Delete them once you no longer need them. |
| **Phones cannot check the certificate** | It is self-signed, so a phone shows a warning and cannot tell a false computer on the same network from the right one. Use a certificate the phones trust. |
| **A QR code can be photographed** | Nothing else is asked, so somebody who sees or photographs a QR code could join before the right person, for at most 10 minutes. The officer sees at once that a phone has joined and can remove it. Real use needs a check of identity by staff before the QR code is shown. |
| **HTTP on localhost** | Use HTTPS and `COOKIE_SECURE=true` on any network. |
| **No second sign-in factor** | Needed before more than a demonstration. |
| **A database administrator could remove the history protection** | Send the audit log to a separate system. |
| **The model can be misled** | A speaker who knows about the system can talk in code or try to steer it. The AI looks for indirect talk and still misses some of it, see the evaluation. No alert never means safe. |

The Ollama desktop app checks for its own updates when online. That traffic holds no conversation.
Started with `ollama serve`, and with the network off, the whole system still works.

## Rules built into the product

No voice identification: a side or *Speaker 1* is not proof of who is talking. No emotion or lie detection, no risk score for a person, no automatic
decision, and no connection to a real telephone system.
