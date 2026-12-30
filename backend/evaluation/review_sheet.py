"""A sheet for people who speak Kannada, to check the indirect-talk conversations and their labels.

    python -m evaluation.review_sheet

Reviewers read the conversation and write their own label before looking at the last columns. The
sheet is only written when it does not exist yet, so nobody's answers are overwritten.
"""

import csv
from pathlib import Path

from evaluation import dataset

SHEET = Path(__file__).resolve().parents[2] / "docs" / "kannada_review_sheet.csv"
SIDE = {"prison": "Prison side", "visitor": "Outside caller"}


def main() -> None:
    if SHEET.exists():
        print(f"{SHEET.name} exists already and was left as it is.")
        return
    with SHEET.open("w", encoding="utf-8-sig", newline="") as file:  # the mark is for Excel
        sheet = csv.writer(file)
        sheet.writerow([
            "ID", "Conversation (fictional)", "Is the Kannada natural? (yes/no)",
            "Your label: a category, none, or ambiguous", "Deciding lines", "Comments", "Reviewer",
            "Date", "Author's label", "Also acceptable", "What the author meant",
        ])
        for name in ("coded_final", "coded_tune"):
            for e in dataset.load(name):
                text = "\n".join(f"{line.number + 1}. {SIDE.get(line.speaker, '')}: {line.text}"
                                 for line in e.lines())
                sheet.writerow([f"{name} {e.id}", text, "", "", "", "", "", "", e.expected,
                                ", ".join(sorted(e.also)), e.kind])
    print(f"Wrote {SHEET}")


if __name__ == "__main__":
    main()
