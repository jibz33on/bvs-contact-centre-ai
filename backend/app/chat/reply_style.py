"""Small presentation corrections before the unchanged fact check."""

import re
from collections.abc import Mapping
from types import MappingProxyType

BRITISH_WORDS = MappingProxyType(
    {
        "center": "centre",
        "centers": "centres",
        "prioritize": "prioritise",
        "prioritized": "prioritised",
    }
)
WORDS = re.compile(r"\b(" + "|".join(BRITISH_WORDS) + r")\b", re.IGNORECASE)
BOLD = re.compile(r"\*\*(.+?)\*\*")


def tidy_style(reply: str, facts: Mapping[str, str]) -> str:
    allowed = frozenset(facts.get(key, "").casefold() for key in ("ref", "status"))
    text = BOLD.sub(lambda m: m[0] if m[1].casefold() in allowed else m[1], reply)
    return WORDS.sub(
        lambda m: (
            BRITISH_WORDS[m[0].lower()].capitalize()
            if m[0][0].isupper()
            else BRITISH_WORDS[m[0].lower()]
        ),
        text,
    )
