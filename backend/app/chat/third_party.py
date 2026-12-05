"""Someone asking about another person's application ("I'm Omar, checking for my sister").

The person typing (the speaker) and the person the application belongs to are kept
apart, so replies say "Aisha's visa" and "her passport copy" to Omar, never "your".
Verification is unchanged: the applicant's full name and reference are still required.
"""

import re
from dataclasses import dataclass, replace

from app.cases.application import Application
from app.chat.session_store import SessionMemory

HER, HIS, THEIR = "her", "his", "their"
# fmt: off
RELATIONS = {
    "sister": HER, "wife": HER, "mother": HER, "mum": HER, "mom": HER,
    "daughter": HER, "aunt": HER, "niece": HER, "grandmother": HER, "grandma": HER,
    "girlfriend": HER, "fiancee": HER,
    "brother": HIS, "husband": HIS, "father": HIS, "dad": HIS, "son": HIS,
    "uncle": HIS, "nephew": HIS, "grandfather": HIS, "grandpa": HIS,
    "boyfriend": HIS, "fiance": HIS,
    "friend": THEIR, "cousin": THEIR, "partner": THEIR, "colleague": THEIR,
    "employee": THEIR, "relative": THEIR, "child": THEIR, "parent": THEIR,
}
# fmt: on
_WHO = "|".join(sorted(RELATIONS, key=len, reverse=True))
ON_BEHALF = re.compile(
    rf"\b(?:for|on behalf of|about|asking for|checking for)\s+my\s+(?P<who>{_WHO})\b"
    rf"|\bmy\s+(?P<owner>{_WHO})['’]s\b",
    re.IGNORECASE,
)
# "I'm Omar" inside a longer message; the name itself must be capitalised.
SPEAKER = re.compile(r"\b(?i:i'?m|i am|this is|my name is)\s+(?P<name>[A-Z][a-z]+)\b")
NOT_SPEAKER_NAMES = frozenset({"Checking", "Asking", "Looking", "Here", "Just", "Not"})
UPLOAD_QUESTION = re.compile(
    r"\b(?:can|could|may|should|do)\s+i\s+(?:send|upload|submit|share|give|bring)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Voice:
    """How a reply refers to the person typing and to the application's owner."""

    thanks_name: str | None  # who "Thanks, ..." is said to
    owner: str  # "Your" or "Aisha's", at the start of a sentence
    possessive: str  # "your" or "her"
    behalf: str  # "" or " on her behalf"


def note_asking_for(message: str, memory: SessionMemory) -> SessionMemory:
    """Remember who the speaker is asking for, and the speaker's own first name."""
    match = ON_BEHALF.search(message)
    if match is None:
        return memory
    who = (match["who"] or match["owner"]).lower()
    said = SPEAKER.search(message)
    speaker = (
        said["name"]
        if said and said["name"] not in NOT_SPEAKER_NAMES
        else memory.speaker or memory.introduced_as
    )
    return replace(
        memory,
        asking_for=who,
        speaker=speaker,
        # The introduced name is the speaker's, not a first name of the applicant.
        introduced_as=None if speaker == memory.introduced_as else memory.introduced_as,
    )


def speaker_first_name(memory: SessionMemory) -> str | None:
    if memory.asking_for:
        return memory.speaker
    return memory.name.split()[0].title() if memory.name else None


def voice(memory: SessionMemory, application: Application) -> Voice:
    if memory.asking_for is None:
        return Voice(speaker_first_name(memory), "Your", "your", "")
    possessive = RELATIONS.get(memory.asking_for, THEIR)
    owner = f"{application.name.split()[0].title()}'s"
    return Voice(memory.speaker, owner, possessive, f" on {possessive} behalf")


def asks_to_upload(message: str) -> bool:
    return UPLOAD_QUESTION.search(message) is not None
