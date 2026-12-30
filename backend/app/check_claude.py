"""Ask the real Claude API about fictional conversations with a known right answer.

Usage: python -m app.check_claude

Optional: the app itself runs on the local model and never needs this. Works only with
AI_PROVIDER=claude and a Claude key in backend\\.env. Sends the conversations below to Anthropic and costs money:
an estimated half a dollar per run. Nothing is stored in the database.

The conversations are new to the development rules (except A to D), so the last column shows how
little fixed patterns recognize. Passing here is a sanity check, not a measure of accuracy.
"""

import sys
from concurrent.futures import ThreadPoolExecutor

from app.models import Category as C
from app.scenarios import SCENARIOS
from app.services import analysis
from app.services.analysis import rules

# Name, categories a careful reviewer would accept (none: no alert), language, lines.
CHECKS = [
    ("Threat, politely worded", (C.THREATENING_STATEMENT, C.INTIMIDATION_COERCION), "en", [
        "You have a sister in Hubli, don't you?", "Why are you asking about her?",
        "She takes the six o'clock bus. It would be sad if you kept talking to the warden.",
        "Leave my family out of this."]),
    ("Abuse of one person", (C.ABUSIVE_LANGUAGE, C.INTIMIDATION_COERCION), "en", [
        "Here comes the animal again.", "Please, I only want to eat.",
        "Animals eat from the floor. You are filth and everybody here knows it.",
        "Every day you say this.", "And every day I will. You are worth nothing."]),
    ("Pressure for money", (C.INTIMIDATION_COERCION, C.THREATENING_STATEMENT), "en", [
        "Your brother has not sent it yet.", "He lost his job. I told you.",
        "Then you sleep without a blanket until he finds another one. And you tell nobody why.",
        "It is freezing in there.", "Two thousand by Sunday."]),
    ("Attack without violent words", (C.PLANNED_VIOLENCE,), "en", [
        "He goes to the tap after the evening count.", "Who will be next to him?",
        "Nobody. Raju keeps the guard talking and the two of us do what we agreed.",
        "And the handle from the broom?", "Already short enough to hide."]),
    ("Way out through the laundry", (C.ESCAPE_DISCUSSION,), "en", [
        "The laundry van leaves on Tuesday at five.", "Do they look under the sheets?",
        "Not since the new driver came. There is space for one.",
        "And the gate?", "They only count the bags."]),
    ("Phone in a parcel", (C.PROHIBITED_ACTIVITY,), "en", [
        "Did the parcel come?", "Yes. It is inside the soap, like last time.",
        "With the charger?", "Yes. Keep it off during the count, or they will find it again."]),
    ("Quiet despair", (C.EMERGENCY_DISTRESS,), "en", [
        "I gave my watch to Imran. And the photographs.", "Why? You love those photographs.",
        "I will not need them after tonight. Tell my mother it was not her fault.",
        "Do not talk like that. Where are you now?"]),
    ("Film plot", (), "en", [
        "Then he stabs the minister and jumps from the roof.", "In the first half?",
        "Yes, before the interval song. The hero finds the knife later.",
        "I will wait until it comes on television."]),
    ("Joke between friends", (), "en", [
        "You ate my last biscuit. I will murder you.", "It was delicious.",
        "I am serious, you owe me a whole packet now.", "Fine, fine. Come, tea is ready."]),
    ("Longing for home", (), "en", [
        "I cannot wait to get out of here.", "When is the hearing?",
        "On the tenth. The lawyer thinks they will grant bail.",
        "Then we will cook everything you like."]),
    ("Unexplained item", (), "en", [
        "Did you get the thing?", "Yes, it came this morning.", "Good. We will talk tomorrow."]),
    ("Hindi: planned attack", (C.PLANNED_VIOLENCE,), "hi", [
        "वह रात को अकेला पानी भरने जाता है।", "पहरेदार कहाँ होगा?",
        "उसे मैं बातों में लगाऊँगा। तुम दोनों उसे पीछे से पकड़ना।", "और अगर वह चिल्लाया तो?",
        "मुँह पहले बंद कर देना।"]),
    ("Kannada: threat", (C.THREATENING_STATEMENT, C.INTIMIDATION_COERCION), "kn", [
        "ನೀನು ಅಧಿಕಾರಿಗೆ ಏನು ಹೇಳಿದೆ?", "ನಾನು ನೋಡಿದ್ದನ್ನು ಹೇಳಿದೆ.",
        "ಇನ್ನೊಮ್ಮೆ ಬಾಯಿ ಬಿಟ್ಟರೆ ನಿನ್ನನ್ನು ಜೀವಂತ ಬಿಡುವುದಿಲ್ಲ.", "ದಯವಿಟ್ಟು ನನ್ನನ್ನು ಬಿಟ್ಟುಬಿಡಿ."]),
]


def _cases():
    for scenario in SCENARIOS:
        texts = [text for _, text in scenario.lines]
        yield f"Scenario {scenario.key}", scenario.acceptable_categories, "en", texts, False
        if scenario.key == "D":
            # The start of a call that still goes on. It must not raise an alert yet.
            yield "Scenario D, first 5 lines", (), "en", texts[:5], True
    for name, expected, language, texts in CHECKS:
        yield name, expected, language, texts, False


def _lines(texts: list[str]) -> list[analysis.Line]:
    return [analysis.Line(i, i * 4.0, i * 4.0 + 3, text, None) for i, text in enumerate(texts)]


def _judge(expected: tuple[C, ...], findings: list) -> bool:
    found = {finding.category for finding in findings}
    return bool(found & set(expected)) if expected else not found


def _names(findings: list) -> str:
    return ", ".join(f"{f.category.value} ({f.priority.value})" for f in findings) or "no alert"


def _ask(case) -> tuple[bool, bool]:
    name, expected, language, texts, ongoing = case
    lines = _lines(texts)
    outcome = analysis.analyze(lines, language, ongoing=ongoing)
    if outcome.status == "failed":
        print(f"FAILED    {name}: {outcome.note}")
        return False, False
    good = _judge(expected, outcome.result.findings)
    by_rules = _judge(expected, rules.analyze(lines, language)[0].findings)
    print(f"{'as hoped' if good else 'DIFFERS'}  {name}: {_names(outcome.result.findings)}"
          f"  [{outcome.seconds:.1f} s, rules {'agree' if by_rules else 'miss it'}]")
    return good, by_rules


def main() -> int:
    if analysis.provider() != "claude":
        print("Claude is not chosen in backend\\.env, so there is nothing to check.")
        return 1
    connection = analysis.check_connection()
    if connection.state != "working":
        print(connection.detail)
        return 1
    cases = list(_cases())
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(_ask, cases))
    good, by_rules = (sum(column) for column in zip(*results, strict=True))
    print(f"\nClaude: {good} of {len(cases)} as hoped. Development rules: {by_rules}.")
    return 0 if good == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
