# Performance

Written by `python -m evaluation.report` from measurements by `python -m evaluation.performance` on the development laptop (RTX 4060 Laptop, 8 GB; i7-13650HX; 24 GB RAM).

## qwen3:4b-instruct

| Measure | Value |
|---|---|
| Loading Whisper | 5.5 s |
| Loading the AI model | 4.2 s |
| GPU memory with an AI model loaded, before Whisper | 3494 MB |
| GPU memory with Whisper | 5099 MB |
| GPU memory with both | 5087 MB of 8188 |
| AI model size in memory, share on GPU | 3.1 GB, 100% |
| Word error rate, four clean computer-voice recordings | 0% |

| Audio | Lines | Transcription | AI analysis | Peak GPU memory | Peak GPU load | Peak RAM in use |
|---|---|---|---|---|---|---|
| 30 s | 6 | 1.5 s | 4.4 s | 5471 MB | 97% | 15.7 GB |
| 60 s | 13 | 2.9 s | 7.3 s | 5513 MB | 100% | 15.7 GB |
| 300 s | 62 | 13.9 s | 11.7 s | 5515 MB | 100% | 15.9 GB |

RAM is everything in use on the laptop, including the browser and Docker.

## qwen3:4b

| Measure | Value |
|---|---|
| Loading Whisper | 5.4 s |
| Loading the AI model | 4.2 s |
| GPU memory with an AI model loaded, before Whisper | 3494 MB |
| GPU memory with Whisper | 5099 MB |
| GPU memory with both | 5087 MB of 8188 |
| AI model size in memory, share on GPU | 3.1 GB, 100% |
| Word error rate, four clean computer-voice recordings | 0% |

| Audio | Lines | Transcription | AI analysis | Peak GPU memory | Peak GPU load | Peak RAM in use |
|---|---|---|---|---|---|---|
| 30 s | 6 | 1.4 s | 8.9 s | 5503 MB | 100% | 15.7 GB |
| 60 s | 13 | 2.9 s | 5.7 s | 5513 MB | 100% | 15.5 GB |
| 300 s | 62 | 13.8 s | 6.4 s | 5513 MB | 100% | 15.6 GB |

RAM is everything in use on the laptop, including the browser and Docker.

## Telephones at the same time: 5 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-003 | C (en) | ABCDE | 29.7 s | 26 s | 2 (0) | 6.7 s | 19.7 | emergency_distress (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-002 | B (en) | ABCDE | 30.1 s | 22 s | 2 (0) | 7.4 s | n/a | none | yes | none | one channel | n/a | 6360 MB |
| PHONE-005 | E (kn) | ABCDE | 27.4 s | 23 s | 3 (0) | 10.0 s | 78.8 | intimidation_coercion (high, qwen3:4b), threatening_statement (medium, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-004 | D (en) | ABCDE | 42.7 s | 24 s | 3 (0) | 7.8 s | 32.7 | planned_violence (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-001 | A (en) | ABCDE | 27.8 s | 20 s | 4 (0) | 6.3 s | 67.5 | threatening_statement (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |

## Telephones at the same time: 2, 2, 2 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-002 | C (en) | AC | 29.7 s | 7 s | 3 (0) | 6.8 s | 6.0 | emergency_distress (critical, qwen3:4b) | yes | none | one channel | n/a | 5291 MB |
| PHONE-001 | A (en) | AC | 27.8 s | 5 s | 4 (0) | 5.9 s | 30.0 | threatening_statement (critical, qwen3:4b) | yes | none | one channel | n/a | 5291 MB |
| PHONE-001 | B (en) | BE | 30.1 s | 17 s | 3 (0) | 6.3 s | 21.3 | planned_violence (critical, qwen3:4b) | yes | none | one channel | n/a | 6449 MB |
| PHONE-002 | E (kn) | BE | 27.4 s | 15 s | 4 (0) | 8.4 s | 33.3 | threatening_statement (critical, qwen3:4b) | yes | none | one channel | n/a | 6449 MB |
| PHONE-002 | F (hi) | DF | 21.5 s | 13 s | 4 (0) | 9.0 s | n/a | none | yes | none | one channel | n/a | 6360 MB |
| PHONE-001 | D (en) | DF | 42.7 s | 14 s | 5 (0) | 7.8 s | 23.7 | prohibited_activity (high, qwen3:4b), intimidation_coercion (high, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |

## Telephones at the same time: 3, 3 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-002 | C (en) | ACE | 29.7 s | 10 s | 3 (0) | 7.0 s | 9.4 | emergency_distress (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-001 | A (en) | ACE | 27.8 s | 14 s | 3 (0) | 5.9 s | 33.8 | intimidation_coercion (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-003 | E (kn) | ACE | 27.4 s | 17 s | 3 (1) | 9.4 s | 27.5 | threatening_statement (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-002 | D (en) | BDF | 42.7 s | 18 s | 3 (0) | 9.5 s | 26.9 | prohibited_activity (high, qwen3:4b), intimidation_coercion (high, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-001 | B (en) | BDF | 30.1 s | 17 s | 3 (0) | 5.9 s | 24.4 | planned_violence (critical, qwen3:4b) | yes | none | one channel | n/a | 6360 MB |
| PHONE-003 | F (hi) | BDF | 21.5 s | 16 s | 4 (0) | 8.3 s | n/a | none | yes | none | one channel | n/a | 6360 MB |

## Telephones at the same time: 1 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-001 | F (hi) | F | 21.5 s | 12 s | 4 (0) | 8.5 s | n/a | none | yes | none | one channel | n/a | 6251 MB |

## Telephones at the same time: 3 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-001 | G (kn) | GHI | 42.0 s | 29 s | 4 (0) | 11.5 s | n/a | none | yes | none | 7 of 7 | 30.7 | 6371 MB |
| PHONE-002 | H (kn) | GHI | 32.0 s | 24 s | 3 (0) | 11.3 s | n/a | none | yes | none | 5 of 5 | 44.2 | 6371 MB |
| PHONE-003 | I (kn) | GHI | 32.9 s | 25 s | 3 (0) | 7.9 s | 81.7 | threatening_statement (critical, qwen3:4b) | yes | none | 8 of 8 | 55.5 | 6371 MB |

## Telephones at the same time: 4 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-004 | L (kn) | GIJL | 32.5 s | 28 s | 2 (0) | 7.5 s | 66.6 | emergency_distress (critical, qwen3:4b) | yes | none | 5 of 5 | 61.0 | 6691 MB |
| PHONE-001 | G (kn) | GIJL | 42.0 s | 37 s | 3 (0) | 10.9 s | n/a | none | yes | none | 7 of 7 | 87.8 | 6691 MB |
| PHONE-002 | I (kn) | GIJL | 32.9 s | 29 s | 2 (0) | 10.3 s | 135.4 | prohibited_activity (high, qwen3:4b), threatening_statement (critical, qwen3:4b), escape_discussion (high, qwen3:4b) | yes | none | 8 of 8 | 118.7 | 6691 MB |
| PHONE-003 | J (kn) | GIJL | 43.2 s | 39 s | 3 (0) | 7.8 s | 60.3 | emergency_distress (critical, qwen3:4b) | yes | none | 5 of 5 | 44.8 | 6691 MB |

## Telephones at the same time: 3 calls

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-003 | L (kn) | JKL | 32.5 s | 22 s | 3 (0) | 13.6 s | 62.7 | emergency_distress (critical, qwen3:4b) | yes | none | 6 of 6 | 53.2 | 6561 MB |
| PHONE-001 | J (kn) | JKL | 43.2 s | 31 s | 3 (0) | 15.5 s | 106.3 | planned_violence (critical, qwen3:4b) | yes | none | 5 of 5 | 64.3 | 6561 MB |
| PHONE-002 | K (kn) | JKL | 36.2 s | 32 s | 2 (0) | 12.1 s | 155.6 | threatening_statement (critical, qwen3:4b) | yes | none | 5 of 5 | 77.7 | 6561 MB |

## Telephones at the same time: 3 calls, with the optional Kannada speech model

Model `qwen3:4b`. Prerecorded audio at normal speed. This is a simulation, not a phone line.

| Telephone | Scenario | Together with | Audio | Farthest behind | Readings (failed) | Mean reading | First alert after the words | Alerts | Own telephone only | Words of other calls | Lines on the right side | Slowest text | Peak GPU memory |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| PHONE-003 | L (kn) | JKL | 32.5 s | 22 s | 4 (0) | 10.3 s | 32.2 | emergency_distress (critical, qwen3:4b) | yes | none | 7 of 7 | 25.9 | 6635 MB |
| PHONE-001 | J (kn) | JKL | 43.2 s | 31 s | 4 (0) | 10.5 s | 71.0 | planned_violence (critical, qwen3:4b) | yes | none | 8 of 8 | 46.9 | 6635 MB |
| PHONE-002 | K (kn) | JKL | 36.2 s | 28 s | 4 (0) | 9.9 s | n/a | none | yes | none | 7 of 7 | 66.3 | 6635 MB |

## Earlier: one call at a time with qwen3:4b-instruct

Prerecorded audio played at normal speed. This is a simulation, not a phone line.

| Scenario | Audio | Readings | Mean reading | First alert | Delay after the words | Alerts |
|---|---|---|---|---|---|---|
| A | 27.8 s | 5 | 8.3 s | 9.7 s | 7.1 | prohibited_activity (medium, qwen3:4b-instruct), intimidation_coercion (high, qwen3:4b-instruct), intimidation_coercion (medium, qwen3:4b-instruct) |
| B | 30.1 s | 6 | 5.6 s | 13.6 s | 10.2 | threatening_statement (critical, qwen3:4b-instruct) |
| C | 29.7 s | 6 | 3.8 s | 9.2 s | 3.9 | emergency_distress (critical, qwen3:4b-instruct) |
| D | 42.7 s | 8 | 6.2 s | 21.6 s | 8.7 | prohibited_activity (high, qwen3:4b-instruct), planned_violence (high, qwen3:4b-instruct), intimidation_coercion (medium, qwen3:4b-instruct) |

## Earlier: one call at a time with qwen3:4b

Prerecorded audio played at normal speed. This is a simulation, not a phone line.

| Scenario | Audio | Readings | Mean reading | First alert | Delay after the words | Alerts |
|---|---|---|---|---|---|---|
| A | 27.8 s | 5 | 5.8 s | 30.0 s | 15.3 | intimidation_coercion (critical, qwen3:4b) |
| B | 30.1 s | 6 | 4.6 s | 13.9 s | 10.5 | threatening_statement (critical, qwen3:4b) |
| C | 29.7 s | 6 | 4.7 s | 9.0 s | 3.7 | emergency_distress (critical, qwen3:4b) |
| D | 42.7 s | 8 | 5.7 s | 28.8 s | 11.1 | prohibited_activity (high, qwen3:4b), intimidation_coercion (critical, qwen3:4b) |
