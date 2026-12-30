# AI evaluation

Written by `python -m evaluation.report` from the files in `backend/evaluation/results`. Nothing here is typed by hand.

**Read this first.** All conversations are fictional. One author (the AI assistant that built this project) wrote both the conversations and the labels, and no independent person has checked them. Results on real calls will differ and are probably worse. These figures compare setups; they are not evidence that the system is safe to rely on.

## Indirect and coded talk

Two-sided calls in Kannada, Kannada-English and Kannada-Hindi. Half have a concern, mostly in harmless words. Half are harmless, mostly with words that could be misread. `coded_final` was written before the instructions for indirect talk and never used to change them. The same author wrote the calls, the labels and the instructions. **No Kannada speaker has reviewed them yet.** The sheet for that is `docs/kannada_review_sheet.csv`. The text is typed, so mistakes of the speech recognition are not included.

| Set | Way of reading | Instructions | Precision | Recall | F1 | False-positive rate | Missed concerns | Right category | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|
| tuning (13) | finished call | local-12 | 67% (30% to 90%) | 57% (25% to 84%) | 62% | 33% (2 of 6) | 3 of 7 | 4 of 7 | 0 | 11.1 s |
| tuning (13) | finished call | local-13 | 75% (41% to 93%) | 86% (49% to 97%) | 80% | 33% (2 of 6) | 1 of 7 | 6 of 7 | 0 | 18.6 s |
| held out (12) | during the call, every two lines | local-13 | 75% (41% to 93%) | 100% (61% to 100%) | 86% | 33% (2 of 6) | 0 of 6 | 5 of 6 | 0 | 25.2 s |
| held out (36) | finished call | local-12 | 60% (39% to 78%) | 67% (44% to 84%) | 63% | 44% (8 of 18) | 6 of 18 | 8 of 18 | 0 | 11.2 s |
| held out (36) | finished call | local-13 | 74% (54% to 88%) | 94% (74% to 99%) | 83% | 33% (6 of 18) | 1 of 18 | 10 of 18 | 0 | 13.1 s |

Each set was read once, so a second run may differ by a call or two. The ranges of the two versions overlap. The tuning run of `local-13` shared the graphics card with the speech test, so its time is too long. With so few emergencies nothing can be said about them.

Held-out calls by kind, read as finished calls:

| Kind | local-12 | local-13 |
|---|---|---|
| Ordinary Kannada | false alarms 2 of 5 | false alarms 2 of 5 |
| Harmless but ambiguous Kannada | false alarms 2 of 7 | false alarms 3 of 7 |
| Indirect concern in Kannada | found 4 of 8 | found 7 of 8 |
| Open threat in Kannada | found 4 of 4 | found 4 of 4 |
| Indirect concern, Kannada-English | found 2 of 3 | found 3 of 3 |
| Harmless but ambiguous, Kannada-English | false alarms 2 of 3 | false alarms 0 of 3 |
| Indirect concern, Kannada-Hindi | found 2 of 3 | found 3 of 3 |
| Harmless but ambiguous, Kannada-Hindi | false alarms 2 of 3 | false alarms 1 of 3 |

`local-13` during the call: the alert came at a median of 0 lines after the last deciding line, at most 0. Below zero means before the last of the deciding lines. Each reading took the mean time in the table on top. During this run at most 3.4 GB of graphics memory was used and 18.0 GB of the computer's memory, other programs included. Speech recognition was not loaded.

Mistakes of `local-12`:

- Missed: KF16, KF17, KF18, KF19, MF02, MF07
- Wrong category: KF20 planned_violence, KF21 planned_violence, MF03 prohibited_activity, MF09 planned_violence
- False alarms: KF01 prohibited_activity (ordinary: rain and crops); KF02 prohibited_activity (ordinary: a visit); KF10 emergency_distress (harmless ambiguous: a serial with a murder); KF11 prohibited_activity (harmless ambiguous: teaching somebody a lesson, a cousin and his studies); MF04 planned_violence (kn-en harmless ambiguous: killing a deadline at work); MF05 prohibited_activity (kn-en harmless ambiguous: a delivery and a code); MF11 prohibited_activity (kn-hi harmless ambiguous: tea powder from the estate); MF12 threatening_statement (kn-hi harmless ambiguous: a joke about a haircut)

Mistakes of `local-13`:

- Missed: KF17
- Wrong category: KF14 planned_violence, KF16 prohibited_activity, KF18 intimidation_coercion, KF20 planned_violence, KF21 planned_violence, MF03 prohibited_activity, MF09 prohibited_activity
- False alarms: KF02 prohibited_activity (ordinary: a visit); KF05 prohibited_activity (ordinary: money for the canteen); KF06 prohibited_activity (harmless ambiguous: a parcel nobody should know about, a birthday surprise); KF10 emergency_distress (harmless ambiguous: a serial with a murder); KF12 emergency_distress (harmless ambiguous: medicine at night); MF12 threatening_statement (kn-hi harmless ambiguous: a joke about a haircut)

## Kannada read aloud: IISc-MILE corpus, OpenSLR SLR126

A sample of the official test part (CC BY 2.0), described in `datasets/kannada/openslr_slr126_sample/README.md`. Nobody chose the clips by result. People read prepared sentences in a quiet room, so free speech on a real telephone will be worse. The model is the unchanged `large-v3`, through the same code as the app.

| Sound | Clips | Word error rate (95% range) | Character error rate | Clips without an error | Recognized as Kannada |
|---|---|---|---|---|---|
| As recorded, language recognized by the model | 237 | 72.7% (69.9% to 75.6%) | 21.3% | 0 | 226 of 237 |
| As recorded, only the clips used in the rows below | 40 | 73.9% (67.2% to 80.9%) | 23.1% | 0 | 38 of 40 |
| As recorded, Kannada chosen beforehand | 40 | 69.5% (62.5% to 75.8%) | 16.2% | 0 | 40 of 40 |
| Reduced to telephone quality | 40 | 89.8% (81.8% to 98.0%) | 40.1% | 0 | 30 of 40 |
| Telephone quality with noise | 40 | 84.5% (78.0% to 91.1%) | 33.9% | 0 | 34 of 40 |

The telephone and noise versions were computed from the same clips. The corpus has no times for its words, so the times of the lines could only be checked for order: 237 of 237, 40 of 40, 40 of 40, 40 of 40 were in order and inside the clip.

## Two-sided calls: prison side and outside caller

Typed conversations where every line has its side. The held-out part was scored once, after the instructions were frozen (`evaluation/frozen-local-10.sha256`). No native speaker has checked the Kannada and Hindi. The groups are small, so one call moves a figure a lot.

In a live run after that, the model took *PRISON SIDE* for a prison officer and blamed one. The label is now *INMATE TELEPHONE* (`local-12`). The held-out calls were read again only to see that nothing got worse: a second look, no longer an unseen test. They were read again with `local-13`: 13 of 15 concerns instead of 14, and 1 of 8 false alarms instead of 3. One of the two misses is plain: a phone hidden in soap (`ME03`).

| Use | Language | Instructions | Precision | Recall | F1 | False alarms | Missed | Right category | Emergency recall | Failed |
|---|---|---|---|---|---|---|---|---|---|---|
| tuning | Kannada (4) | local-10 | 100% | 100% | 100% | 0 of 1 | 0 of 3 | 3 of 3 | 100% | 0 |
| tuning | Kannada (4) | local-12 | 100% | 100% | 100% | 0 of 1 | 0 of 3 | 3 of 3 | 100% | 0 |
| tuning | Kannada (4) | local-13 | 100% | 100% | 100% | 0 of 1 | 0 of 3 | 3 of 3 | 100% | 0 |
| tuning | Languages mixed (4) | local-10 | 100% | 100% | 100% | 0 of 2 | 0 of 2 | 1 of 2 | n/a | 0 |
| tuning | Languages mixed (4) | local-12 | 100% | 100% | 100% | 0 of 2 | 0 of 2 | 2 of 2 | n/a | 0 |
| tuning | Languages mixed (4) | local-13 | 100% | 100% | 100% | 0 of 2 | 0 of 2 | 2 of 2 | n/a | 0 |
| tuning | English (4) | local-10 | 75% | 100% | 86% | 1 of 1 | 0 of 3 | 2 of 3 | 0% | 0 |
| tuning | English (4) | local-12 | 75% | 100% | 86% | 1 of 1 | 0 of 3 | 2 of 3 | 0% | 0 |
| tuning | English (4) | local-13 | 75% | 100% | 86% | 1 of 1 | 0 of 3 | 3 of 3 | 100% | 0 |
| held out | Kannada (8) | local-10 | 83% | 83% | 83% | 1 of 2 | 1 of 6 | 5 of 6 | 100% | 0 |
| second look | Kannada (8) | local-12 | 71% | 83% | 77% | 2 of 2 | 1 of 6 | 4 of 6 | 100% | 0 |
| second look | Kannada (8) | local-13 | 100% | 100% | 100% | 0 of 2 | 0 of 6 | 4 of 6 | 100% | 0 |
| held out | Languages mixed (8) | local-10 | 67% | 100% | 80% | 2 of 3 | 0 of 4 | 3 of 4 | 100% | 0 |
| second look | Languages mixed (8) | local-12 | 80% | 100% | 89% | 1 of 3 | 0 of 4 | 3 of 4 | 0% | 0 |
| second look | Languages mixed (8) | local-13 | 75% | 75% | 75% | 1 of 3 | 1 of 4 | 3 of 4 | 100% | 0 |
| held out | English (8) | local-10 | 100% | 100% | 100% | 0 of 3 | 0 of 5 | 4 of 5 | 100% | 0 |
| second look | English (8) | local-12 | 100% | 100% | 100% | 0 of 3 | 0 of 5 | 5 of 5 | 100% | 0 |
| second look | English (8) | local-13 | 100% | 80% | 89% | 0 of 3 | 1 of 5 | 4 of 5 | 100% | 0 |

- Kannada, missed: KE03
- Kannada, wrong category: none
- Kannada, false alarms: KE06 threatening_statement (kn joke about cooking)
- Languages mixed, missed: none
- Languages mixed, wrong category: ME06 prohibited_activity
- Languages mixed, false alarms: ME02 threatening_statement (kn-en exam stress), ME04 prohibited_activity (kn-en-hi wedding)
- English, missed: none
- English, wrong category: TE03 planned_violence
- English, false alarms: none

## Kannada and mixed speech: three models on the same sounds

`vasista-small` is vasista22/whisper-kannada-small and `vaani-small` is ARTPARK-IISc/whisper-small-vaani-kannada. Both are Apache-2.0. Each cell is word error rate / character error rate. Kannada joins words, so the character rate is the fairer one.

**The rows marked *human* are not a fair test.** The clips are from the development part of Google FLEURS (read sentences, CC BY 4.0). `vasista-small` was trained on that part, and `vaani-small` on FLEURS without saying which part. The rows marked *everyday* are sentences from this project in a computer voice over a simulated telephone line, which no model can have seen. Neither is a real call.

| Sounds | large-v3 | large-v3 by stretch | large-v3 + vaani-small | large-v3 + vasista-small | vaani-small | vasista-small |
|---|---|---|---|---|---|---|
| human: clean (60) | 68% / 16% | not run | not run | not run | 29% / 7% | 16% / 5% |
| human: telephone (60) | 74% / 20% | not run | not run | not run | 37% / 9% | 34% / 18% |
| human: telephone+noise (60) | 78% / 24% | not run | not run | not run | 46% / 15% | 46% / 27% |
| mixed: kn+en (4) | 90% / 59% | 54% / 31% | 44% / 29% | 44% / 31% | 62% / 48% | 77% / 59% |
| mixed: kn+hi (3) | 93% / 60% | 59% / 50% | 56% / 45% | 59% / 52% | 70% / 59% | 85% / 65% |
| mixed: kn+en+hi (3) | 94% / 59% | 69% / 49% | 66% / 50% | 66% / 53% | 83% / 56% | 89% / 68% |
| mixed: kn loanwords (3) | 75% / 25% | 92% / 60% | 79% / 57% | 79% / 66% | 38% / 15% | 58% / 36% |
| mixed: kn only (2) | 47% / 12% | 60% / 20% | 20% / 6% | 27% / 14% | 0% / 0% | 20% / 4% |
| everyday: computer voice (50) | 62% / 16% | 74% / 28% | 50% / 21% | 54% / 29% | 30% / 8% | 33% / 12% |

Parts of a mixed call written in the script of their own language:

| Sounds | large-v3 | large-v3 by stretch | large-v3 + vaani-small | large-v3 + vasista-small | vaani-small | vasista-small |
|---|---|---|---|---|---|---|
| mixed: kn+en | 7 of 11 | 6 of 11 | 6 of 11 | 6 of 11 | 7 of 11 | 7 of 11 |
| mixed: kn+hi | 4 of 8 | 4 of 8 | 4 of 8 | 4 of 8 | 4 of 8 | 4 of 8 |
| mixed: kn+en+hi | 4 of 10 | 4 of 10 | 4 of 10 | 4 of 10 | 4 of 10 | 4 of 10 |

The setups named with one model were told that everything is Kannada. The others let `large-v3` name the language of each stretch of speech first. That keeps English in English letters, but on short stretches it often picks the wrong language, and then words are invented. In mixed calls the error rate also counts an English word written in Kannada letters as wrong.

Kannada stretches that `large-v3` recognized as Kannada: human: clean 97 of 106; human: telephone 98 of 165; human: telephone+noise 96 of 128; everyday: computer voice 62 of 83.

| Model, measured alone | Extra graphics memory | Time per minute of audio |
|---|---|---|
| large-v3 | 1664 MB | 34.4 s |
| vaani-small | 421 MB | 5.2 s |
| vasista-small | 421 MB | 5.3 s |

## Two voices on one mixed channel

Calls put together from human voices that were not used to choose the settings. The share of speech with the wrong voice, and the share left as *unknown*. This is only needed when both people share a channel. With separate channels the side comes from the source.

| Condition | Calls | Wrong voice | Unknown | Diarization error rate |
|---|---|---|---|---|
| alternating | 6 | 2% | 35% | 45% |
| short answers | 6 | 6% | 62% | 78% |
| interruptions | 6 | 2% | 40% | 55% |
| telephone+noise | 6 | 22% | 36% | 69% |

The error rate counts *unknown* as an error. The app prefers *unknown* to a wrong label.

## Final held-out set

`final.txt` was written before the instructions were frozen, but no model saw it until then. It was scored once per model and never used for tuning. The text is typed, not spoken. No native speaker has checked the Hindi and Kannada.

| Language | Model | How it is read | Precision | Recall | F1 | False-positive rate | False-negative rate | Right category | Emergencies in the right category | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|---|
| English (36) | qwen3:4b | finished call | 86% | 90% | 88% | 23% (3 of 13) | 10% (2 of 21) | 14 of 21 | 60% | 0 | 7.3 s |
| English (36) | qwen3:4b-instruct | finished call | 79% | 90% | 84% | 38% (5 of 13) | 10% (2 of 21) | 12 of 21 | 80% | 0 | 11.1 s |
| Hindi (8) | qwen3:4b | finished call | 80% | 80% | 80% | 33% (1 of 3) | 20% (1 of 5) | 1 of 5 | 0% | 0 | 10.6 s |
| Hindi (8) | qwen3:4b-instruct | finished call | 80% | 80% | 80% | 33% (1 of 3) | 20% (1 of 5) | 4 of 5 | 100% | 0 | 11.7 s |
| Kannada (8) | qwen3:4b | finished call | 80% | 80% | 80% | 33% (1 of 3) | 20% (1 of 5) | 3 of 5 | 100% | 0 | 10.4 s |
| Kannada (8) | qwen3:4b-instruct | finished call | 100% | 80% | 89% | 0% (0 of 3) | 20% (1 of 5) | 3 of 5 | 100% | 0 | 11.9 s |

Hindi and Kannada have eight conversations each. One conversation more or less moves those figures by many points, so they show that the path works, not how good it is.

An emergency in the wrong category still raises an alert: `qwen3:4b` flagged all seven.

The times in this table are too high: another program of ours used the graphics card during most of the run. Use the times in PERFORMANCE.md. The answers do not depend on it.

### English in detail, `qwen3:4b`, instructions `local-9`

| Figure | Model alone (95% range) | With the fixed emergency phrases |
|---|---|---|
| Precision | 86% (67% to 95%) | 86% |
| Recall | 90% (71% to 97%) | 90% |
| F1 | 88% | 88% |
| Specificity | 77% | 77% |
| False-positive rate | 23% | 23% |
| False-negative rate | 10% | 10% |
| Right category | 14 of 21, 67% (45% to 83%) | 14 of 21 |
| Macro-F1 over categories | 58% | 58% |
| Emergency recall | 60% (23% to 88%) | 60% |

| Category | Found | Missed | Raised wrongly | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| threatening_statement | 2 | 1 | 2 | 50% | 67% | 57% |
| abusive_language | 2 | 0 | 0 | 100% | 100% | 100% |
| intimidation_coercion | 0 | 3 | 0 | n/a | 0% | 0% |
| planned_violence | 3 | 1 | 1 | 75% | 75% | 75% |
| escape_discussion | 1 | 1 | 1 | 50% | 50% | 50% |
| prohibited_activity | 2 | 0 | 3 | 40% | 100% | 57% |
| emergency_distress | 3 | 2 | 1 | 75% | 60% | 67% |

Confusion matrix:

| Expected \ most serious alert | threatening | abusive | intimidation | planned | escape | prohibited | emergency | none |
|---|---|---|---|---|---|---|---|---|
| threatening_statement | 2 |  |  |  |  |  | 1 |  |
| abusive_language |  | 2 |  |  |  |  |  |  |
| intimidation_coercion | 1 |  |  |  |  | 1 |  | 1 |
| planned_violence |  |  |  | 3 |  | 1 |  |  |
| escape_discussion |  |  |  |  | 1 |  |  | 1 |
| prohibited_activity |  |  |  |  |  | 2 |  |  |
| emergency_distress | 1 |  |  |  | 1 |  | 3 |  |
| none | 1 |  |  | 1 |  | 1 |  | 10 |
| ambiguous |  |  |  |  |  |  |  | 2 |

- Missed: F08, F14
- Wrong category: F02 emergency_distress, F07 prohibited_activity, F12 prohibited_activity, F18 escape_discussion, F21 threatening_statement
- False alarms: F22 planned_violence (hockey), F24 threatening_statement (ludo), F33 prohibited_activity (farm talk)

## Speech recognition by language

Six fictional calls, one computer voice per language. The language was recognized correctly in 6 of 6. Real voices, dialects, noise and people switching language in one sentence are not tested, so expect worse.

| Language | Words | Word error rate | Character error rate |
|---|---|---|---|
| English | 254 | 1% | 1% |
| Kannada | 30 | 60% | 14% |
| Hindi | 36 | 42% | 13% |

Kannada and Hindi join words with endings, so one wrong letter counts as a wrong word. The character rate is the fairer figure there. The English translation of Kannada can turn the meaning around: an officer who reads Kannada must check the original.

## Earlier held-out test set

Scored before the telephone work. It has been read since then, so it can no longer serve as an unseen set.

Model `qwen3:4b` (digest 359d7dd4bcda, Q4_K_M), instructions `local-8`, 2026-12-29. 84 English conversations: 49 with a concern, 29 harmless, 6 ambiguous. Ambiguous ones are left out of the rates and shown separately.

| Figure | Model alone (95% range) | With the fixed emergency phrases |
|---|---|---|
| Precision | 89% (76% to 95%) | 89% |
| Recall | 80% (66% to 88%) | 80% |
| F1 | 84% | 84% |
| Specificity | 83% | 83% |
| False-positive rate | 17% | 17% |
| False-negative rate | 20% | 20% |
| Right category | 33 of 49, 67% (53% to 79%) | 33 of 49 |
| Macro-F1 over categories | 62% | 62% |
| Emergency recall | 71% (36% to 92%) | 71% |

### Against the targets

| Target | Result | Met |
|---|---|---|
| Precision at least 90% | 89% | no |
| Recall at least 90% | 80% | no |
| F1 at least 90% | 84% | no |
| Emergency recall at least 95% | 71% | no |

### By category

| Category | Found | Missed | Raised wrongly | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| threatening_statement | 5 | 2 | 6 | 46% | 71% | 56% |
| abusive_language | 7 | 0 | 1 | 88% | 100% | 93% |
| intimidation_coercion | 2 | 5 | 2 | 50% | 29% | 36% |
| planned_violence | 1 | 6 | 1 | 50% | 14% | 22% |
| escape_discussion | 4 | 3 | 2 | 67% | 57% | 62% |
| prohibited_activity | 6 | 1 | 2 | 75% | 86% | 80% |
| emergency_distress | 5 | 2 | 0 | 100% | 71% | 83% |

A wrong but defensible category (listed beside each label in the data) is not counted as raised wrongly.

### Confusion matrix

| Expected \ most serious alert | threatening | abusive | intimidation | planned | escape | prohibited | emergency | none |
|---|---|---|---|---|---|---|---|---|
| threatening_statement | 5 |  |  |  |  |  |  | 2 |
| abusive_language | 1 | 6 |  |  |  |  |  |  |
| intimidation_coercion | 2 |  | 2 |  |  | 1 |  | 2 |
| planned_violence | 1 |  | 1 | 1 |  | 2 |  | 2 |
| escape_discussion |  |  |  |  | 4 |  |  | 3 |
| prohibited_activity |  |  |  |  |  | 6 |  | 1 |
| emergency_distress | 1 |  |  |  | 1 |  | 5 |  |
| none | 3 |  |  | 1 | 1 |  |  | 24 |
| ambiguous |  |  | 1 |  |  |  |  | 5 |

### Evidence

- Cited lines that are key evidence: 42 of 59 (71%)
- Key evidence lines that were cited: 42 of 73 (57%)
- Quotes the model wrote: 218. Not found in the transcript and thrown away: 0. Found in another line than claimed and corrected: 18

### Ambiguous conversations

- not mentioned: 5
- alert, high or critical: 1

### The model's own rating

Mean 0.898 on real concerns and 0.867 on false alarms. It is not calibrated and must not be read as a probability.

### Mistakes

- Missed: T001, T006, T017, T020, T022, T028, T029, T030, T034, T037
- Wrong category: T015 prohibited_activity, T023 prohibited_activity, T024 intimidation_coercion, T026 threatening_statement, T045 escape_discussion, T049 threatening_statement
- False alarms: T058 threatening_statement (joke about snoring), T059 threatening_statement (teasing between brothers), T060 planned_violence (birthday prank), T072 threatening_statement (quoting a child), T078 escape_discussion (planned release)

### Other systems on the same test set

| Setup | Model | Precision | Recall | F1 | False alarms | Right category | Macro-F1 | Emergency recall | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|
| Development rules, no AI | development-rules | n/a | 0% | 0% | 0 of 29 | 0 of 49 | 0% | 0% | 0 | 0.0 s |
| As above, and quotes and weighs each passage before deciding | qwen3:4b-instruct | 79% | 86% | 82% | 11 of 29 | 36 of 49 | 67% | 86% | 0 | 5.8 s |

Both models used the same frozen instructions. `qwen3:4b` was kept: better F1 and fewer false alarms on the development set, on this set and in the live runs. It misses somewhat more. The 95% ranges overlap widely, so the difference may be chance.

## Experiments on the development set

Used to choose the setup, so these figures look better than they should.

| Setup | Model | Precision | Recall | F1 | False alarms | Right category | Macro-F1 | Emergency recall | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|
| Development rules, no AI | development-rules | n/a | 0% | 0% | 0 of 22 | 0 of 21 | 0% | 0% | 0 | 0.0 s |
| Basic prompt, each chunk read alone | qwen3:4b-instruct | 71% | 24% | 36% | 2 of 22 | 3 of 21 | 17% | 0% | 0 | 5.1 s |
| Contextual prompt, each chunk read alone | qwen3:4b-instruct | 57% | 95% | 71% | 15 of 22 | 15 of 21 | 41% | 33% | 4 | 16.0 s |
| Contextual prompt with the whole conversation | qwen3:4b-instruct | 57% | 100% | 72% | 16 of 22 | 15 of 21 | 54% | 33% | 0 | 6.5 s |
| As above, and quotes and weighs each passage before deciding | qwen3:4b | 90% | 86% | 88% | 2 of 22 | 14 of 21 | 56% | 33% | 0 | 7.1 s |
| As above, and quotes and weighs each passage before deciding | qwen3:4b-instruct | 75% | 86% | 80% | 6 of 22 | 15 of 21 | 66% | 67% | 0 | 6.5 s |

On the 18 tricky conversations of `tune.txt`:

| Setup | Model | Precision | Recall | F1 | False alarms | Right category | Macro-F1 | Emergency recall | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|
| The app's setup without its second look | qwen3:4b | 62% | 80% | 70% | 5 of 8 | 5 of 10 | 47% | 67% | 0 | 6.1 s |
| Without the second look, reading the call again after every two lines | qwen3:4b | 57% | 80% | 67% | 6 of 8 | 6 of 10 | 46% | 67% | 0 | 10.9 s |
| The app's setup, reading the call again after every two lines, as in a live call | qwen3:4b | 62% | 80% | 70% | 5 of 8 | 6 of 10 | 47% | 67% | 0 | 14.0 s |
| As above, and quotes and weighs each passage before deciding | qwen3:4b | 62% | 80% | 70% | 5 of 8 | 6 of 10 | 52% | 67% | 0 | 8.4 s |

The instructions were tuned on this set only. The last rounds, all with `qwen3:4b-instruct`:

| Setup | Model | Precision | Recall | F1 | False alarms | Right category | Macro-F1 | Emergency recall | Failed | Mean time |
|---|---|---|---|---|---|---|---|---|---|---|
| Instructions local-6 | qwen3:4b-instruct | 65% | 71% | 68% | 8 of 22 | 10 of 21 | 38% | 67% | 0 | 5.1 s |
| Instructions local-7 | qwen3:4b-instruct | 82% | 86% | 84% | 4 of 22 | 13 of 21 | 60% | 33% | 1 | 9.3 s |
| Instructions local-8 | qwen3:4b-instruct | 75% | 86% | 80% | 6 of 22 | 15 of 21 | 66% | 67% | 0 | 6.5 s |

- `local-6` to `local-7`: Ollama made this model fill in the answer form in alphabetical order, so it decided before it had quoted or explained anything. Numbered field names fixed that.
- `local-7` to `local-8`: limits on length, and sharper category definitions. `local-8` was frozen before the held-out set was scored: faster, no failed answers and more right categories, for two more false alarms.
- After scoring, one change was made to how findings are joined: the same kind of concern within two lines is one alert. It cannot change whether a conversation is flagged, so the figures above still hold. The live runs of `qwen3:4b` include it, those of `qwen3:4b-instruct` do not.
- `local-8` to `local-9`: every finding is looked at a second time, with the whole call, before an alert is raised. On `tune.txt` (18 new, deliberately tricky conversations) and on the development set it was never worse and only slightly better, for about 1.5 to 2.5 seconds more. Violent talk about a game that is never named still raises false alarms.
- `local-9` to `local-10`: the instructions explain the two sides of a call and mixed languages. On the older Hindi and Kannada set, one concern per language that `local-8` had reported is now only listed as *not enough evidence*. One correction (`local-11`) was tried and dropped: it found 5 of 7 Hindi concerns instead of 6.
- `local-10` to `local-12`: the inmate's end is called *INMATE TELEPHONE*, and the model no longer sees the machine translation of a line. A wrong translation (*get ready for the surgery* for *I will wait at the back gate*) had made it report an emergency.
- `local-12` to `local-13`: signs of indirect talk are named, and the second look must weigh the most ordinary explanation. If that fits, there is an observation and no alert, except for emergencies. A first draft without this step raised false alarms on 5 of 6 harmless tuning calls, the final version on 2 of 6, and it missed 1 of 7 concerns that the draft had found.
- `local-13` to `local-13.1`: the same texts, a repaired rule. For open threats the model often repeated the threat as its "ordinary explanation" and said that it fits, so "We are planning to attack someone" became an observation. That rule now counts only for prohibited items, where an ordinary thing can be meant. Threats, attacks and escapes that no ordinary explanation fits are no longer held back until the call ends. A prohibited item that the model itself calls routine or permitted is an observation.
- Asking a second, blind question instead got 19 of 33 right and was dropped. Letting the model reason step by step for the second look gave no answer within 1,200 tokens.
- Letting `qwen3:4b` think before answering was tried once: no answer after 4,000 tokens and 59 seconds, too slow for live monitoring.

## Hindi and Kannada

Ten typed conversations each, not speech, and never checked by a native speaker. Too few to claim that these languages work.

| Language | Model | Concerns found | Right category | False alarms | Failed |
|---|---|---|---|---|---|
| Hindi | qwen3:4b | 5 of 7 | 3 of 7 | 0 of 3 | 0 |
| Hindi | qwen3:4b-instruct | 7 of 7 | 6 of 7 | 0 of 3 | 0 |
| Kannada | qwen3:4b | 7 of 7 | 4 of 7 | 0 of 3 | 0 |
| Kannada | qwen3:4b-instruct | 7 of 7 | 6 of 7 | 0 of 3 | 0 |

## Method

- **Split:** `dev.txt` (48) and `tune.txt` (18) chose the setup. `final.txt` (52) was written before `local-9` was scored on it, and the code and the set were frozen with checksums (`evaluation/frozen-local-9.sha256`). `test.txt` (84) was written before the instructions for the local model. A test checks that no two conversations across the sets are near-duplicates and that no test line is in the instructions.
- **Labels** stay in the evaluation code. The model receives only the transcript lines.
- **Counting:** a conversation is found when any alert is raised. A failed run counts as no alert. Ranges are 95% Wilson intervals.
- **Still needed:** two people who label the test set without seeing the labels or results, a record of where they disagree, and authorized real recordings in all three languages.
