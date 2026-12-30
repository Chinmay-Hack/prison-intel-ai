# Judge demo, about 6 minutes

**Best opening, if two phones have been tried at the venue:** start with a real call. Live Monitoring, **Start call**
on PHONE-001. One phone scans the QR code of the prisoner side, the other that of the visitor side, both tap
**Start Call**, go apart, and talk in Kannada for a minute. Transcript lines need about
20 to 30 seconds. Try it on the venue's network first. If phones cannot reach the computer, use its mobile hotspot.
Say: "Both people joined on a page and were told that the call is recorded. This cannot listen to ordinary calls."
The steps are in the README. The table below is the version with prerecorded calls, under **Demo and Testing**.
That screen is not in the menu: follow the link at the top of **Live Monitoring**, or open `/demo`.

**Ten minutes before:** start everything (see the README), sign in as `officer` in a normal window, as
`superintendent` in a private one, and as `admin` in another browser. Each has its own screens. As administrator, open
**System Health** and press **Test again**. Play one call to the end, so both AI models are
loaded. Turn the sound on. Close heavy programs.

| Time | Screen | Do | Say |
|---|---|---|---|
| 0:00 | Superintendent: Operations Overview | Point at pending reviews and telephones | "Officers cannot listen to every inmate call. This helps them find the few that need a person." |
| 0:25 | Administrator: Facilities and Telephones | Show the five stations | "An ID names a telephone, never a person." |
| 0:40 | Administrator: Facilities and Telephones | **Add telephones**: Block D, number `D-01`, reference `DEMO-AUTHORIZATION`, leave the ID empty | "The system gives the next ID. Nothing is fixed to five telephones." |
| 1:10 | Officer: Demo and Testing | Read the label aloud: simulated, prerecorded audio | "No real line is connected." |
| 1:20 | Demo and Testing | PHONE-001: **J. Hospital visit** (Kannada). At once PHONE-003: **L. Call for help** (Kannada) | "Two calls at the same time. Each has two sides, the inmate and the outside caller, on separate channels." |
| 1:45 | Live Monitoring | Watch both cards | "Kannada first, English below it for the officer. The emergency goes first. If a call has to wait, the card says so." |
| 2:20 | PHONE-001 call | Open it | "It starts as an ordinary hospital visit. The AI flagged it from the whole conversation. If the category is wrong, say so: the officer corrects it in the finding." |
| 2:50 | Alert Center | Filter by PHONE-001, open the alert, **Play evidence** | "Telephone, call, exact time and the words. And: NOT VERIFIED." |
| 3:20 | Alert | **Acknowledge**, **Assign to me**, **Record finding** | "The officer decides. The AI's text is never overwritten." |
| 3:50 | Alert | **Create incident** and add the alert from PHONE-003 | "Each alert keeps its own telephone." |
| 4:15 | Superintendent: Operations Overview | Filter by Block A | "Counts follow at once." |
| 4:30 | Administrator: Reports, then Audit and Security | Show *By telephone*; search the alert ID | "Every step has a name and a time, and nobody can edit it." |
| 5:00 | Demo and Testing | PHONE-002: **K. Cricket** (Kannada and English) | "Strong words, harmless talk. If the AI flags it, it is still only a request to listen. Finding: *Concern not confirmed*." |
| 5:40 | Any | Close | "Everything ran on this laptop, without internet. We measured the mistakes and publish them." |

If there is time: **I** has three languages in one call, **G** is an ordinary family call, and **A** to **F**
have both people on one channel, where voices are only estimated.

**Expect a delay.** Two-sided calls have twice the sound, and all calls share one graphics card. With
three at once, alerts came 1 to 2.5 minutes after the words. Show two at once, say openly that they
take turns, and use the waiting time to talk about Telephones and the Alert Center.

**If live monitoring fails:** open an alert that is already stored, or upload a file from `demo_audio`
on Recorded Audio. If the AI is down, the screen says so. Say that this is on purpose: nothing
pretends to be the AI.

**Likely questions**

- *Is this connected to a prison?* No. That needs the telephone exchange, legal approval and notice to
  the people recorded.
- *How accurate is it?* Show `docs/EVALUATION.md`. The texts are fictional and labelled by us.
- *How many telephones?* Any number can be registered. Calls at the same time are limited by the
  graphics card, see `docs/PERFORMANCE.md`.
- *Does it know who is speaking?* It knows which end of the line, when the source keeps two channels. It
  never knows which person, and does not try.
- *Why is the English odd?* It is a machine translation and often wrong: in one of our runs "he cannot
  breathe now" became "is now dead". The screen says *English, may be wrong*. The Kannada is the record.
- *Who can do what?* Four roles with separate work, see `docs/ROLES.md`. The administrator cannot read a
  conversation, the analyst cannot act on an alert, and an officer cannot close an incident alone.
- *Did a Kannada speaker check it?* Not yet. The Kannada was written for this demo and needs a native
  reviewer. `docs/kannada_review_sheet.csv` is ready for one: 49 fictional calls with room for corrections.
