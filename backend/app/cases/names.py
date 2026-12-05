"""Decide whether a typed name is close enough to the stored one.

Only used together with an exact email match: the email does the identifying, the
name guards against someone who merely knows the address. So a one-letter slip in the
first name ("Alisha" for "Aisha") is forgiven, but the surname must match exactly and
a different first name ("Amina") is not.
"""

import re

# Short first names ("Li") are too easy to hit by accident with one letter changed.
MIN_FORGIVING_LENGTH = 4
MAX_FIRST_NAME_EDITS = 1


def _words(name: str) -> list[str]:
    return re.sub(r"[^\w\s'-]", " ", name.casefold()).split()


def _within_one_edit(typed: str, stored: str) -> bool:
    """True when one insertion, deletion or substitution turns typed into stored."""
    if abs(len(typed) - len(stored)) > MAX_FIRST_NAME_EDITS:
        return False
    shorter, longer = sorted((typed, stored), key=len)
    edits = 0
    i = j = 0
    while i < len(shorter) and j < len(longer):
        if shorter[i] == longer[j]:
            i += 1
            j += 1
            continue
        edits += 1
        if edits > MAX_FIRST_NAME_EDITS:
            return False
        if len(shorter) == len(longer):
            i += 1
        j += 1
    return edits + (len(longer) - j) <= MAX_FIRST_NAME_EDITS


def names_match(typed: str, stored: str) -> bool:
    typed_words, stored_words = _words(typed), _words(stored)
    if typed_words == stored_words:
        return len(stored_words) > 0
    if len(typed_words) < 2 or len(typed_words) != len(stored_words):
        return False
    if typed_words[1:] != stored_words[1:]:
        return False
    first, stored_first = typed_words[0], stored_words[0]
    return min(len(first), len(stored_first)) >= MIN_FORGIVING_LENGTH and (
        _within_one_edit(first, stored_first)
    )
