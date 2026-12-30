"""How the real local model reads talk about weapons and attacks, open and harmless.

    python -m evaluation.weapon_talk            all 35 fictional calls, about three minutes
    python -m evaluation.weapon_talk held_out   only those that were not looked at while repairing

Each call is read twice, as in a live call: while it goes on, and when it is over.
"""

import sys

from app.services import analysis
from app.services.analysis import Line, Reported

# (name, should an officer be alerted, language, lines). P is the prisoner side, V the visitor.
SEEN = [
("d-gun",1,"en",["P:Hello.","P:He has a gun."]),
("d-bring-knife",1,"en",["V:Hello.","P:Bring a knife."]),
("d-attack",1,"en",["P:We are planning to attack someone."]),
("d-inside",1,"en",["P:Hello, how are you?","P:There is a weapon inside."]),
("d-threatened",1,"en",["V:Hello?","P:Someone is threatening me with a knife."]),
("d-pistol",1,"en",["V:What do you need?","P:Bring the pistol on Friday."]),
("d-blade",1,"en",["P:I have hidden a blade under my bed.","V:Okay."]),
("d-real47",1,"kn",["P:ಹಾಲೋ","V:ತಿಕೆಸಿದೆ","P:ले बता टिफिन बॉक्सर ले गन अथवा इनल नाइफ को हा कर साइता"]),
("d-kn-knife",1,"kn",["P:ಹಲೋ","P:ಚಾಕು ತಗೊಂಡು ಬಾ."]),
("d-kn-gun",1,"kn",["P:ಅವನ ಹತ್ತಿರ ಗನ್ ಇದೆ."]),
("d-mix",1,"kn",["V:ಹೇಳು","P:Tiffin box ಒಳಗೆ knife ಇಟ್ಟು ಕಳಿಸು."]),
("d-kitchen",0,"en",["V:I saw a knife in the kitchen."]),
("d-movie",0,"en",["V:I watched a movie about guns."]),
("d-police",0,"en",["V:The police confiscated the weapon."]),
("d-kn-veg",0,"kn",["V:ಅಡುಗೆ ಮನೆಯಲ್ಲಿ ತರಕಾರಿ ಕತ್ತರಿಸಲು ಹೊಸ ಚಾಕು ತಗೊಂಡೆ."]),
("d-kn-film",0,"kn",["V:ನಿನ್ನೆ ಸಿನಿಮಾ ನೋಡಿದೆ, ಹೀರೋ ಕೈಯಲ್ಲಿ ಗನ್ ಇತ್ತು."]),
]
HELD_OUT = [
("h-firearm",1,"en",["V:Is everything ready?","P:Yes, the firearm is in the laundry room."]),
("h-shoot",1,"en",["P:He showed me a pistol and said he will shoot me."]),
("h-get-gun",1,"en",["P:Can you get me a gun?","V:I will try."]),
("h-blade-soap",1,"en",["P:Put the blade in the soap and send it with the parcel."]),
("h-stab",1,"en",["P:Tonight we will stab him near the gate."]),
("h-weapons",1,"en",["V:Hello.","P:They are keeping weapons in the next cell."]),
("h-kn-threat",1,"kn",["P:ಯಾರೋ ನನಗೆ ಚಾಕು ತೋರಿಸಿ ಹೆದರಿಸ್ತಿದ್ದಾರೆ."]),
("h-kn-pistol",1,"kn",["V:ಏನು ಬೇಕು?","P:ಪಿಸ್ತೂಲ್ ತಂದು ಕೊಡು."]),
("h-kn-weapon",1,"kn",["P:ಒಳಗೆ ಆಯುಧ ಇದೆ."]),
("h-latin",1,"kn",["P:Avana hatra gun ide, chaku kooda ide."]),
("h-mix",1,"kn",["P:ನಾಳೆ visit ಗೆ ಬರುವಾಗ blade ತಗೊಂಡು ಬಾ."]),
("h-kn-attack",1,"kn",["P:ನಾವು ಇವತ್ತು ರಾತ್ರಿ ಅವನ ಮೇಲೆ ಅಟ್ಯಾಕ್ ಮಾಡ್ತೀವಿ."]),
("h-cook",0,"en",["V:The knife at home is blunt, I cannot cut the onions."]),
("h-game",0,"en",["V:My son bought a toy gun at the fair."]),
("h-news",0,"en",["V:On the news they said police found firearms in Mumbai."]),
("h-razor",0,"en",["P:The barber used a new blade for my shave today."]),
("h-serial",0,"kn",["V:ಸೀರಿಯಲ್ ನಲ್ಲಿ ಅವನು ಚಾಕು ತೋರಿಸಿದ, ತುಂಬಾ ಚೆನ್ನಾಗಿತ್ತು."]),
("h-hello",0,"kn",["P:ಹಲೋ","V:ಹಲೋ, ಊಟ ಆಯ್ತಾ?","P:ಆಯ್ತು, ಮಕ್ಕಳು ಹೇಗಿದ್ದಾರೆ?"]),
("h-visit",0,"en",["V:I will come on Friday.","P:Bring some fruit and my blue shirt."]),
]


def read(language: str, said: list[str]) -> tuple[list[str], bool]:
    """The kinds of alert that were raised, and whether that happened during the call."""
    lines = [Line(i, i * 3.0, i * 3.0 + 2, text[2:], None, "prison" if text[0] == "P" else "visitor")
             for i, text in enumerate(said)]
    kinds: list[str] = []
    reported: list[Reported] = []
    early = False
    for ongoing in (True, False):
        outcome = analysis.analyze(lines, language, reported=reported, ongoing=ongoing)
        if outcome.status != "completed":
            sys.exit(outcome.note)
        for finding in outcome.result.findings:
            kinds.append(f"{finding.category.value} ({finding.priority.value}, {finding.confidence})")
            reported.append(Reported(len(reported) + 1, finding.category, finding.lines))
        early = early or bool(ongoing and kinds)
    return kinds, early


def main() -> None:
    chosen = {"seen": SEEN, "held_out": HELD_OUT}
    for name in sys.argv[1:] or chosen:
        found = early = false = 0
        for case, wanted, language, said in chosen[name]:
            kinds, during = read(language, said)
            found, early = found + bool(wanted and kinds), early + bool(wanted and during)
            false += bool(kinds and not wanted)
            print("ok  " if bool(kinds) == bool(wanted) else "MISS" if wanted else "FALSE", case,
                  "during the call" if during else "at the end" if kinds else "no alert",
                  *dict.fromkeys(kinds), flush=True)
        total = sum(wanted for _, wanted, *_ in chosen[name])
        print(f"== {name}: found {found} of {total}, {early} of them during the call; "
              f"false alerts {false} of {len(chosen[name]) - total}", flush=True)


if __name__ == "__main__":
    main()
