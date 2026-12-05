"""Match sample FAQ entries by weighted keyword overlap."""

import re
from dataclasses import dataclass

from app.knowledge.faq_data import FAQ, FaqEntry

__all__ = ["FAQ", "FaqEntry", "FaqMatch", "match_faq", "match_faqs"]
# "How much is it and how long does it take?" asks two questions.
CLAUSE_BREAK = re.compile(r"\band\b|\balso\b|[?;]")
MAX_ANSWERS = 2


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


def match_faqs(text: str) -> tuple[FaqMatch, ...]:
    """One answer per question asked, best first: up to two different entries."""
    best = match_faq(text)
    if best is None:
        return ()
    found = [best]
    for clause in CLAUSE_BREAK.split(text):
        match = match_faq(clause)
        if match and all(match.entry.id != seen.entry.id for seen in found):
            found.append(match)
    return tuple(found[:MAX_ANSWERS])
