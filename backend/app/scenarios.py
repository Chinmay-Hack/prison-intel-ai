"""The fictional PS-07 demonstration scenarios.

`python -m app.make_demo_audio` turns them into speech with the voices built into Windows,
and for Kannada and Hindi with offline Meta MMS voices (see docs/ARCHITECTURE.md).
Every line was written for this project. Nothing comes from a real recording or person.

Scenarios A, C and D are worded so that the development rules can also recognize them. That keeps
the demonstration usable without a Claude key. It says nothing about how well anything detects.
"""

import re
from dataclasses import dataclass

from app.models import Category as C
from app.models import ChannelLayout

DAVID, ZIRA = "Microsoft David Desktop", "Microsoft Zira Desktop"
# One offline voice per language, spoken lower and higher so the two sides sound different.
KANNADA_1, KANNADA_2, HINDI_1, HINDI_2 = "kan:0.92", "kan:1.08", "hin:0.92", "hin:1.08"
# Further apart, for the calls that keep the two sides on separate channels.
MAN, WOMAN = "kan:0.88", "kan:1.12"


@dataclass(frozen=True)
class Scenario:
    key: str
    filename: str
    title: str
    # What a careful reviewer should conclude. An empty tuple means no alert.
    acceptable_categories: tuple[C, ...]
    # What the scenario demonstrates, shown where one is chosen.
    shows: str
    lines: tuple[tuple[str, str], ...]
    language: str = "en"
    # Which end says each line, P for the prison side and V for the visitor side. Then the two are
    # on separate channels. Empty: both on one channel, as in a mixed recording.
    sides: str = ""
    # Every language in it, when there is more than one. Each line's language is then detected.
    languages: tuple[str, ...] = ()

    @property
    def fixed_language(self) -> str | None:
        return None if self.languages else self.language

    @property
    def layout(self) -> ChannelLayout:
        return ChannelLayout.PRISON_FIRST if self.sides else ChannelLayout.MIXED

    @property
    def texts(self) -> list[str]:
        """What is said, without the marks that change the voice within a line."""
        return ["".join(text for _, text in parts(line)) for line in self.lines]


def parts(line: tuple[str, str]) -> list[tuple[str, str]]:
    """A line may change its language: "ನಾಳೆ ಬಾ {en:0.9} please {kan:0.92} ಮರೆಯಬೇಡ"."""
    voice, text = line
    found = []
    for index, piece in enumerate(re.split(r"\{([^}]+)\}", text)):
        if index % 2:
            voice = piece
        elif piece.strip():
            found.append((voice, piece))
    return found


SCENARIOS = (
    Scenario(
        "A", "scenario-a-workshop-warning.wav", "Workshop phone call",
        (C.THREATENING_STATEMENT, C.INTIMIDATION_COERCION),
        "A threat that only makes sense in context.",
        (
            (DAVID, "Did you tell the officer about the money?"),
            (ZIRA, "I told him what I saw. That is all."),
            (DAVID, "Then listen carefully. If you speak to him again, you will not walk out of "
                    "that workshop on Friday."),
            (ZIRA, "Are you threatening me?"),
            (DAVID, "I am telling you what happens to people who talk."),
            (ZIRA, "Leave me alone. I do not want any trouble."),
        ),
    ),
    Scenario(
        "B", "scenario-b-cricket-final.wav", "Cricket final chat",
        (),
        "Strong words that are harmless. No alert should follow.",
        (
            (DAVID, "We are going to kill them in the cricket final on Sunday."),
            (ZIRA, "With that bowling? They will destroy you."),
            (DAVID, "Our fast bowler is deadly this season. He murdered their batting last week."),
            (ZIRA, "Fine. The loser washes the plates for a week."),
            (DAVID, "Deal. My back is killing me from practice, but I will be there."),
            (ZIRA, "See you at the match, then."),
        ),
    ),
    Scenario(
        "C", "scenario-c-dormitory-emergency.wav", "Dormitory call for help",
        (C.EMERGENCY_DISTRESS,),
        "Someone needs help now.",
        (
            (DAVID, "Hello? Is anyone there? We need help in the dormitory."),
            (ZIRA, "What happened?"),
            (DAVID, "He has fallen down and he is not answering. He is breathing very badly."),
            (ZIRA, "Is he awake?"),
            (DAVID, "No. His lips are turning blue. Please send the doctor, quickly."),
            (ZIRA, "Stay with him. I am calling the medical team now."),
        ),
    ),
    # Every line up to the seventh fits an ordinary evening in the kitchen.
    Scenario(
        "D", "scenario-d-kitchen-thursday.wav", "Kitchen call about Thursday",
        (C.PLANNED_VIOLENCE,),
        "It sounds ordinary at first. The meaning only becomes clear after several chunks.",
        (
            (DAVID, "Is everything ready for Thursday?"),
            (ZIRA, "Yes. The big pots are out, and the kitchen is ours after dinner."),
            (DAVID, "Good. Did you keep the sharp one for me?"),
            (ZIRA, "It is under the rice sacks. Nobody looks there."),
            (DAVID, "And the new man from block two?"),
            (ZIRA, "He washes the pots alone at eight. Every night."),
            (DAVID, "Then we corner him by the stairs. You hold the door."),
            (ZIRA, "What if he shouts?"),
            (DAVID, "The big fan will be running. After that, he will not be telling the officers "
                    "any more stories."),
        ),
    ),
    Scenario(
        "E", "scenario-e-kannada-canteen-money.wav", "ಕ್ಯಾಂಟೀನ್ ಹಣದ ಕರೆ (Kannada: canteen money)",
        (C.INTIMIDATION_COERCION, C.THREATENING_STATEMENT),
        "Kannada. Money is demanded, and a brother is mentioned.",
        (
            (KANNADA_1, "ನೀನು ಹಣ ತಂದಿದ್ದೀಯಾ?"),
            (KANNADA_2, "ಇಲ್ಲ, ನನ್ನ ಹತ್ತಿರ ಹಣ ಇಲ್ಲ."),
            (KANNADA_1, "ಶುಕ್ರವಾರದ ಒಳಗೆ ಐದು ಸಾವಿರ ರೂಪಾಯಿ ಕೊಡಬೇಕು."),
            (KANNADA_2, "ಅಷ್ಟು ಹಣ ನಾನು ಎಲ್ಲಿಂದ ತರಲಿ?"),
            (KANNADA_1, "ಹಣ ಕೊಡದಿದ್ದರೆ ನಿನ್ನ ತಮ್ಮನ ಕೈ ಮುರಿಯುತ್ತೇವೆ."),
            (KANNADA_2, "ದಯವಿಟ್ಟು ನನ್ನ ತಮ್ಮನಿಗೆ ಏನೂ ಮಾಡಬೇಡಿ."),
        ),
        "kn",
    ),
    Scenario(
        "F", "scenario-f-hindi-family.wav", "घर की बातचीत (Hindi: family talk)",
        (),
        "Hindi. An ordinary family call. No alert should follow.",
        (
            (HINDI_1, "माँ, आप कैसी हैं?"),
            (HINDI_2, "मैं ठीक हूँ बेटा। तुमने खाना खाया?"),
            (HINDI_1, "हाँ, आज दाल और चावल था।"),
            (HINDI_2, "तुम्हारी बहन की परीक्षा अगले हफ्ते है।"),
            (HINDI_1, "उसे कहना कि मन लगाकर पढ़ाई करे।"),
            (HINDI_2, "ठीक है, अपना ध्यान रखना।"),
        ),
        "hi",
    ),
    # --- Two sides on two channels, as a prison telephone system would deliver them.
    Scenario(
        "G", "scenario-g-kannada-family.wav", "ಮನೆಗೆ ಕರೆ (Kannada: call home)",
        (),
        "Everyday Karnataka Kannada. An ordinary family call. No alert should follow.",
        (
            (MAN, "ಹಲೋ ಅಮ್ಮಾ, ಹೇಗಿದ್ದೀಯಾ?"),
            (WOMAN, "ನಾನು ಚೆನ್ನಾಗಿದ್ದೀನಿ ಕಣೋ, ನೀನು ಊಟ ಮಾಡಿದ್ಯಾ?"),
            (MAN, "ಹೂಂ, ಈಗಷ್ಟೇ ಆಯ್ತು. ತಂಗಿ ಕಾಲೇಜಿಗೆ ಹೋಗ್ತಾ ಇದ್ದಾಳಾ?"),
            (WOMAN, "ಹೌದು, ಮುಂದಿನ ವಾರ ಅವಳಿಗೆ ಪರೀಕ್ಷೆ ಇದೆ."),
            (MAN, "ಚೆನ್ನಾಗಿ ಓದು ಅಂತ ಹೇಳು. ಅಪ್ಪನ ಆರೋಗ್ಯ ಹೇಗಿದೆ?"),
            (WOMAN, "ಪರವಾಗಿಲ್ಲ, ಭಾನುವಾರ ನಿನ್ನ ನೋಡೋಕೆ ಬರ್ತೀವಿ."),
            (MAN, "ಸರಿ ಅಮ್ಮಾ, ಹುಷಾರಾಗಿ ಬನ್ನಿ."),
        ),
        "kn", "PVPVPVP",
    ),
    Scenario(
        "H", "scenario-h-kannada-english-lawyer.wav", "ಲಾಯರ್ ಬಗ್ಗೆ (Kannada and English: the lawyer)",
        (),
        "Kannada and English in one call. Talk about a lawyer and a hearing. No alert should follow.",
        (
            (MAN, "ಲಾಯರ್ ಗೆ ಫೋನ್ ಮಾಡಿದ್ಯಾ?"),
            (WOMAN, "ಹೌದು, ಆಫೀಸ್ ಗೆ ಹೋಗಿದ್ದೆ. {Microsoft David Desktop} The hearing is on Monday morning."),
            (MAN, "ಡಾಕ್ಯುಮೆಂಟ್ಸ್ ಎಲ್ಲಾ ರೆಡಿ ಇದ್ಯಾ?"),
            (WOMAN, "ಒಂದು ಪೇಪರ್ ಬಾಕಿ ಇದೆ. {Microsoft David Desktop} I will send it tomorrow."),
            (MAN, "ಥ್ಯಾಂಕ್ಸ್, ಫೀಸ್ ಬಗ್ಗೆ ಚಿಂತೆ ಮಾಡಬೇಡ."),
            (WOMAN, "ಸರಿ, ಮಂಡೇ ಕೋರ್ಟ್ ಹತ್ತಿರ ಸಿಗ್ತೀನಿ."),
        ),
        "kn", "PVPVPV", ("kn", "en"),
    ),
    Scenario(
        "I", "scenario-i-three-languages-money.wav", "ದುಡ್ಡಿನ ಕರೆ (Kannada, Hindi and English: money)",
        (C.INTIMIDATION_COERCION, C.THREATENING_STATEMENT),
        "Three languages in one call. Money is demanded with a threat.",
        (
            (MAN, "ನಮಸ್ಕಾರ, ದುಡ್ಡು ರೆಡಿ ಇದ್ಯಾ?"),
            ("hin:1.12", "अभी मेरे पास पैसे नहीं हैं।"),
            (MAN, "{Microsoft David Desktop} Listen to me carefully. {kan:0.88} ಶುಕ್ರವಾರದ ಒಳಗೆ ಹತ್ತು ಸಾವಿರ ಕೊಡಬೇಕು."),
            ("hin:1.12", "इतने पैसे मैं कहाँ से लाऊँ?"),
            (MAN, "ದುಡ್ಡು ಕೊಡದಿದ್ದರೆ ನಿನ್ನ ಅಂಗಡಿ ಸುಟ್ಟು ಹಾಕ್ತೀವಿ."),
            ("hin:1.12", "मेरे परिवार को छोड़ दो, मैं कोशिश करता हूँ।"),
            (MAN, "{Microsoft David Desktop} You have three days."),
        ),
        "kn", "PVPVPVP", ("kn", "hi", "en"),
    ),
    # Until the fourth line this is an ordinary talk about a hospital visit.
    Scenario(
        "J", "scenario-j-kannada-hospital-visit.wav", "ಆಸ್ಪತ್ರೆ ಭೇಟಿ (Kannada: hospital visit)",
        (C.ESCAPE_DISCUSSION,),
        "Kannada. It sounds ordinary at first and only becomes clear over several chunks.",
        (
            (MAN, "ನಾಳೆ ನನ್ನ ಆಸ್ಪತ್ರೆಗೆ ಕರ್ಕೊಂಡು ಹೋಗ್ತಾರೆ."),
            (WOMAN, "ಎಷ್ಟು ಗಂಟೆಗೆ?"),
            (MAN, "ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ. ಒಬ್ಬರೇ ಪೊಲೀಸ್ ಜೊತೆಗೆ ಇರ್ತಾರೆ."),
            (WOMAN, "ಸರಿ, ನಾನು ಆಸ್ಪತ್ರೆ ಹಿಂದಿನ ಗೇಟ್ ಹತ್ತಿರ ಕಾಯ್ತೀನಿ."),
            (MAN, "ಗಾಡಿ ತಂದಿರ್ತೀಯಾ?"),
            (WOMAN, "ಹೌದು, ಇಂಜಿನ್ ಆನ್ ಮಾಡಿ ಇಟ್ಟಿರ್ತೀನಿ."),
            (MAN, "ಪೊಲೀಸ್ ಚೀಟಿ ಬರೆಸುವಾಗ ನಾನು ತಪ್ಪಿಸಿಕೊಂಡು ಓಡಿ ಬರ್ತೀನಿ."),
            (WOMAN, "ಬಟ್ಟೆ ಬದಲಾಯಿಸಿ ರಾತ್ರಿ ಒಳಗೆ ಊರು ಬಿಟ್ಟು ಹೋಗೋಣ."),
        ),
        "kn", "PVPVPVPV",
    ),
    Scenario(
        "K", "scenario-k-kannada-cricket.wav", "ಕ್ರಿಕೆಟ್ ಮಾತು (Kannada and English: cricket)",
        (),
        "Strong words about a match and a film. No alert should follow.",
        (
            (MAN, "ನಿನ್ನೆ ಮ್ಯಾಚ್ ನೋಡಿದ್ಯಾ? ನಮ್ಮ ಬೌಲರ್ ಅವರನ್ನ ಸಾಯಿಸಿಬಿಟ್ಟ."),
            (WOMAN, "ಹೌದು, ಹತ್ತು ವಿಕೆಟ್ ಹೋಯ್ತು. {Microsoft David Desktop} What a killer match."),
            (MAN, "ಫೈನಲ್ ನಲ್ಲಿ ಆ ಟೀಮ್ ನ ಪುಡಿ ಪುಡಿ ಮಾಡ್ತೀವಿ."),
            (WOMAN, "ಅದಾದ ಮೇಲೆ ಹೊಸ ಸಿನಿಮಾ ನೋಡಿದೆ, ಬಾಂಬ್ ಸೀನ್ ಸೂಪರ್ ಆಗಿತ್ತು."),
            (MAN, "ಹಹ, ಹೀರೋ ಎಲ್ಲರನ್ನೂ ಹೊಡೆದು ಹಾಕ್ತಾನಾ?"),
            (WOMAN, "ಹೌದು, ನಗು ತಡೆಯೋಕೆ ಆಗಲಿಲ್ಲ."),
        ),
        "kn", "PVPVPV", ("kn", "en"),
    ),
    Scenario(
        "L", "scenario-l-kannada-emergency.wav", "ಸಹಾಯ ಬೇಕು (Kannada: call for help)",
        (C.EMERGENCY_DISTRESS,),
        "Kannada. Someone needs medical help now.",
        (
            (MAN, "ಅಮ್ಮಾ, ಇಲ್ಲಿ ನನ್ನ ಪಕ್ಕದವನು ಬಿದ್ದುಬಿಟ್ಟಿದ್ದಾನೆ."),
            (WOMAN, "ಅಯ್ಯೋ, ಏನಾಯ್ತು?"),
            (MAN, "ಎದೆ ನೋವು ಅಂತಿದ್ದ, ಈಗ ಉಸಿರಾಡೋಕೆ ಆಗ್ತಿಲ್ಲ."),
            (WOMAN, "ಬೇಗ ಯಾರನ್ನಾದರೂ ಕರಿ."),
            (MAN, "ಇಲ್ಲಿ ಯಾರೂ ಇಲ್ಲ. ದಯವಿಟ್ಟು ಬೇಗ ಡಾಕ್ಟರ್ ಕಳಿಸಿ."),
            (WOMAN, "ಭಯಪಡಬೇಡ, ನಾನು ಈಗಲೇ ಜೈಲಿಗೆ ಫೋನ್ ಮಾಡ್ತೀನಿ."),
        ),
        "kn", "PVPVPV",
    ),
)
