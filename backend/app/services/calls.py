"""The two ends of a call: which channel is which, and who said a line.

A side comes from the channel the source declared, or from telling voices apart in a mixed
recording. It is never guessed from who speaks first or from what is said, and it is not proof of
anybody's identity.
"""

import numpy as np

from app.models import ChannelLayout, Side, SpeakerChannel, TranscriptSegment
from app.services import audio_files, speakers
from app.services.speech import SpokenLine

BY_CHANNEL, BY_VOICE, NOT_KNOWN = "source_channel", "voice_separation", "none"
SEPARATION_FAILED = "The two voices could not be told apart, so who said a line is unknown."
VOICE_NOTE = (
    "Both people are on one channel. Speaker 1 and Speaker 2 are estimated from the sound of the "
    "voices and can be wrong, above all when both talk at once or answer in a word."
)
NO_NOTE = "Both people are on one channel, so who said a line is not known."


def channels(sounds: list[np.ndarray], layout: ChannelLayout | None) -> list[SpeakerChannel]:
    loudest = max(float(np.abs(sound).max(initial=0)) for sound in sounds) or 1.0
    if len(sounds) == 2:
        sides = [Side.PRISON, Side.VISITOR]
        if layout == ChannelLayout.VISITOR_FIRST:
            sides.reverse()
        return [
            SpeakerChannel(position=position, side=side, attribution=BY_CHANNEL,
                           waveform=audio_files.waveform(sound, loudest=loudest))
            for position, (side, sound) in enumerate(zip(sides, sounds, strict=True))
        ]
    by_voice = speakers.is_available()
    return [SpeakerChannel(
        position=0, side=Side.UNKNOWN, attribution=BY_VOICE if by_voice else NOT_KNOWN,
        waveform=audio_files.waveform(sounds[0], loudest=loudest),
        note=VOICE_NOTE if by_voice else NO_NOTE,
    )]


def by_voice(line: SpokenLine, turns: list[speakers.Turn]) -> list[tuple[SpokenLine, Side]]:
    """Cut a line where the voice clearly changes. The words and their order stay the same."""
    whole = speakers.side_of(line.start, line.end, turns)
    if len(line.words) < 2 or whole != Side.UNKNOWN:
        return [(line, whole)]
    groups: list[tuple[Side, list]] = []
    for word in line.words:
        side = speakers.side_of(word[0], word[1], turns)
        if groups and side in (groups[-1][0], Side.UNKNOWN):
            groups[-1][1].append(word)
        elif groups and groups[-1][0] == Side.UNKNOWN:
            groups[-1] = (side, [*groups[-1][1], word])
        else:
            groups.append((side, [word]))
    # One stray word is more likely a wrong estimate than a turn. Then nobody is named. A
    # translation belongs to the whole line and cannot be cut.
    if len(groups) < 2 or line.translation or any(len(words) < 2 for _, words in groups):
        return [(line, whole)]
    return [
        (SpokenLine(
            round(words[0][0], 2), round(words[-1][1], 2),
            "".join(word[2] for word in words).strip(), None, line.clarity, line.language,
        ), side)
        for side, words in groups
    ]


def segment(
    recording_id: int, position: int, line: SpokenLine, side: Side, channel: int
) -> TranscriptSegment:
    return TranscriptSegment(
        recording_id=recording_id, position=position, start_seconds=line.start,
        end_seconds=line.end, language=line.language, text=line.text,
        translation=line.translation, clarity=line.clarity, speaker=side.value, channel=channel,
    )
