"""Match sample FAQ entries by weighted keyword overlap."""

from dataclasses import dataclass

from app.knowledge.faq_data import FAQ, FaqEntry

__all__ = ["FAQ", "FaqEntry", "FaqMatch", "match_faq"]


@dataclass(frozen=True)
class FaqMatch:
    entry: FaqEntry
    score: int


def match_faq(text: str) -> FaqMatch | None:
    text = text.lower()
    best = None
    for entry in FAQ:
        score = sum(
            2 if " " in keyword else 1 for keyword in entry.keywords if keyword in text
        )
        if score and (best is None or score > best.score):
            best = FaqMatch(entry, score)
    return best
