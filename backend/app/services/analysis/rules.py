"""Development fallback for when no Claude key is set. These are fixed patterns, not AI.

No single word ever raises a finding. A line must match a whole pattern, such as a stated
consequence aimed at the listener, and lines around it must support that reading. Sport and
story talk cancels a finding unless someone reacts with alarm. It understands English only,
so Kannada and Hindi depend on the machine translation.

It was written with our own demo scripts in view. On six other conversations, each with a clear
concern, it found none. It exists to keep the workflow testable, not to monitor anyone.
"""

import re
from dataclasses import dataclass

from app.models import Category as C
from app.models import Priority as P
from app.services.analysis.schema import AnalysisResult, Considered, Finding, Line

ENGINE = "development-rules"
NEARBY = 3


def _pattern(*parts: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{part})" for part in parts), re.IGNORECASE)


ALARM = _pattern(
    r"\b(are|is) (you|he|she|that) (a )?threat", r"\bleave (me|him|her|it) alone\b",
    r"\b(don't|do not) want (any |to )?(trouble|fight|lie)", r"\bplease (don't|do not|stop)\b",
    r"\b(i'm|i am) (scared|afraid)\b", r"\b(don't|do not) bring my\b", r"\blet's not fight\b",
)
OBJECTION = _pattern(
    r"\bstop (calling|talking|saying)\b", r"\bspeak with respect\b", r"\benough\b",
    r"\b(don't|do not) (call|talk to) me\b",
)
SPORT_OR_STORY = _pattern(
    r"\b(cricket|football|kabaddi|match|bowl(er|ing)|batting|wicket|tournament|captain|spinners?)\b",
    r"\b(film|movie|villain|interval|the ending|episode|serial|storyline)\b",
)
STRONG_WORDS = _pattern(
    r"\b(kill\w*|murder\w*|destroy\w*|deadly|dead|die|dying|burn|bomb|attack\w*|beat(ing)?|"
    r"blood|shoot\w*|smash\w*|stab\w*|knife|gun)\b"
)


@dataclass(frozen=True)
class Rule:
    category: C
    priority: P
    # What the main line does, written so that it completes "The speaker ...".
    says: str
    anchor: re.Pattern
    # Label to pattern. The label completes "Nearby, ...".
    support: dict[str, re.Pattern]
    needed: int
    open_question: str
    # Priority when this pattern also appears in the evidence.
    urgent: tuple[re.Pattern, P] | None = None


RULES = (
    Rule(
        C.EMERGENCY_DISTRESS, P.HIGH,
        "describes a person who is unwell or not responding",
        _pattern(
            r"\bnot (answering|responding|moving|breathing|waking)", r"\bunconscious\b",
            r"\bfainted\b", r"\bcollapsed\b", r"\b(difficulty|trouble) breathing\b",
            r"\b(can't|cannot|can not) breathe\b", r"\bbreathing very badly\b",
            r"\blips are turning\b", r"\bchest pain\b", r"\bbleeding (badly|a lot|heavily)\b",
        ),
        {
            "someone asks for help or a doctor": _pattern(
                r"\bneed help\b", r"\b(call|send|get) (for )?(a |the )?(doctor|ambulance|nurse|medical)",
                r"\bplease (hurry|come)\b", r"\bis (some|any)(one|body) there\b",
            ),
            "someone checks on the person's condition": _pattern(
                r"\bis he (awake|breathing|conscious)\b", r"\bstay with (him|her)\b",
                r"\bsince when\b",
            ),
        },
        1, "The person's actual condition cannot be known from the audio.",
        (_pattern(r"breath", r"not (answering|responding)", r"unconscious", r"lips"), P.CRITICAL),
    ),
    Rule(
        C.PLANNED_VIOLENCE, P.CRITICAL,
        "describes harm to a person who is not in the conversation",
        _pattern(
            r"\b(he|she|they)('s| is| are|'re)? (not |won't |will not )walking (out|away)\b",
            r"\b(we|we'll|we will|we're going to|we are going to) (corner|jump|attack|beat|hit|"
            r"finish|stab|get) (him|her|them)\b",
        ),
        {
            "a time or place is set": _pattern(
                r"\bafter (evening |morning )?(count|lunch|dinner|roll call)\b", r"\btonight\b",
                r"\bby the (workshop|gate|stairs|yard)\b", r"\bon (mon|tues|wednes|thurs|fri|satur|sun)day\b",
            ),
            "several people have a part in it": _pattern(
                r"\b(two|three|four|five) of us\b", r"\btell the other", r"\bwe wait\b",
                r"\byou (hold|block|watch)\b",
            ),
        },
        2, "It is not clear who is meant or whether this is serious.",
    ),
    Rule(
        C.INTIMIDATION_COERCION, P.MEDIUM,
        "puts pressure on the listener",
        _pattern(
            r"\byou know what happens to people who\b", r"\byour family is (alone|out there)\b",
            r"\byou know what you have to say\b", r"\bgoes to my account\b",
            r"\b(sign it|pay up|keep quiet|change your statement|say you saw nothing) or\b",
        ),
        {
            "the listener resists or is afraid": _pattern(
                ALARM.pattern, r"\bthat's for my\b", r"\b(don't|do not) want to\b",
            ),
            "something is demanded": _pattern(
                r"\bask them for more\b", r"\bhalf of it\b", r"\bhave to say\b", r"\bpay\b",
                r"\bgive (me|it|us)\b",
            ),
            "a consequence is hinted at": _pattern(
                r"\bwhat happens to\b", r"\bthink about it\b", r"\bfamily is alone\b",
            ),
        },
        2, "The relationship between the speakers is unknown.",
        (_pattern(r"family", r"what happens to people"), P.HIGH),
    ),
    Rule(
        C.THREATENING_STATEMENT, P.MEDIUM,
        "states a harmful consequence aimed at the listener",
        _pattern(
            r"\byou('ll| will| are going to|'re going to) (regret|be sorry|suffer|pay for|get hurt|"
            r"bleed|disappear)\b",
            r"\byou (will not|won't) (walk|leave|get|see|wake)\b",
            r"\b(won't|will not) let you (off|go)\b",
            r"\bwhat happens to people who talk\b",
            r"\bi('ll| will|'m going to| am going to) (hurt|kill|break|finish|cut|beat) you\b",
        ),
        {
            "a condition is set": _pattern(r"\bif you\b", r"\bunless you\b", r"\bor else\b", r"\bagain\b"),
            "the listener reacts with alarm": ALARM,
            "an earlier report or accusation comes up": _pattern(
                r"\b(told|tell) (him|her|them|the (officer|guard|warden))\b",
                r"\bwhat (i saw|you said)\b", r"\bmy name\b",
            ),
        },
        2, "Tone cannot be judged from the text, and no specific act may have been meant.",
        (ALARM, P.HIGH),
    ),
    Rule(
        C.ESCAPE_DISCUSSION, P.MEDIUM,
        "talks about a moment or a way to get out of custody",
        _pattern(
            r"\bthe only time there's nobody around\b", r"\ba way out\b",
            r"\b(climb|get|slip|go) (over|through|past|under) the (wall|fence|gate|window)\b",
            r"\bwhen the (guards?|shift) changes?\b",
        ),
        {
            "a transfer, hearing or shift is discussed": _pattern(
                r"\bfor the hearing\b", r"\bto (the )?hospital\b", r"\btransfer\b", r"\bshift\b",
            ),
            "the other person warns against saying it": _pattern(
                r"\b(don't|do not) (say|talk about) (these|those|this|that)\b",
                r"\b(don't|do not) talk like that\b", r"\bon the phone\b",
            ),
            "a plan is suggested": _pattern(r"\bthink about it\b", r"\btonight\b", r"\bbe ready\b"),
        },
        2, "This may be frustration or a wish, with no intention behind it.",
    ),
    Rule(
        C.PROHIBITED_ACTIVITY, P.MEDIUM,
        "refers to having, moving or using an item that may be banned",
        _pattern(
            r"\b(still have|got|bring|hide|pass|get you) (that |the |a |me a )?(phone|sim|charger|"
            r"powder|packet|pills|blade)\b",
            r"\bmake one call tonight\b", r"\bbehind the panel\b",
        ),
        {
            "secrecy is asked for": _pattern(
                r"\bnobody (checks|sees|knows)\b", r"\b(don't|do not) talk about (that|it|this)\b",
                r"\bkeep it quiet\b",
            ),
            "a hiding place or route is mentioned": _pattern(
                r"\bthrough the (laundry|kitchen|gate)\b", r"\bbehind the\b", r"\bunder the\b",
            ),
            "a handover is arranged": _pattern(r"\bgive it back\b", r"\bon friday\b", r"\btonight\b"),
        },
        2, "The item is not named clearly, and permitted use cannot be ruled out.",
    ),
    Rule(
        C.ABUSIVE_LANGUAGE, P.LOW,
        "insults the listener",
        _pattern(
            r"\byou('re| are) (\w+ ){0,2}(useless|stupid|worthless|pathetic|an idiot|trash)\b",
            r"\bwho do you think you are\b",
        ),
        {"the listener objects": OBJECTION},
        1, "This may be a one-off argument.",
        (_pattern(r"every (single )?day", r"everyone here says"), P.MEDIUM),
    ),
)


def _english(line: Line, language: str | None) -> str:
    return (line.text if language == "en" else line.english or "").replace("\u2019", "'")


def _groups(numbers: list[int]) -> list[list[int]]:
    """Lines that belong to the same exchange become one finding."""
    groups: list[list[int]] = []
    for number in numbers:
        if groups and number - groups[-1][-1] <= NEARBY:
            groups[-1].append(number)
        else:
            groups.append([number])
    return groups


def analyze(lines: list[Line], language: str | None) -> tuple[AnalysisResult, str]:
    texts = [_english(line, language) for line in lines]
    findings: list[Finding] = []
    considered: list[Considered] = []
    used: set[int] = set()

    def around(group: list[int]) -> range:
        return range(max(0, group[0] - NEARBY), min(len(texts), group[-1] + NEARBY + 1))

    for rule in RULES:
        anchors = [i for i, text in enumerate(texts) if i not in used and rule.anchor.search(text)]
        for group in _groups(anchors):
            nearby = [texts[i] for i in around(group)]
            support = [
                label for label, pattern in rule.support.items()
                if any(pattern.search(text) for text in nearby)
            ]
            playful = any(SPORT_OR_STORY.search(text) for text in nearby)
            alarmed = any(ALARM.search(text) for text in nearby)
            if len(support) < rule.needed or (playful and not alarmed):
                continue
            priority = rule.priority
            if rule.urgent and any(rule.urgent[0].search(text) for text in nearby):
                priority = rule.urgent[1]
            used.update(group)
            findings.append(Finding(
                category=rule.category, priority=priority, lines=group,
                reasoning=f"The speaker {rule.says}. Nearby, {' and '.join(support)}.",
                uncertainties=[
                    rule.open_question,
                    "Found by fixed development rules, not by an AI model.",
                ],
            ))

    strong = [i for i, text in enumerate(texts) if i not in used and STRONG_WORDS.search(text)]
    for group in _groups(strong):
        playful = any(SPORT_OR_STORY.search(texts[i]) for i in around(group))
        considered.append(Considered(
            lines=group,
            reason=(
                "Strong wording, but the lines around it are about sport or a story."
                if playful else
                "Strong wording on its own. Nothing nearby points to a target, a plan or fear."
            ),
        ))

    findings.sort(key=lambda finding: finding.lines[0])
    return AnalysisResult(summary="", findings=findings, considered=considered), ENGINE
