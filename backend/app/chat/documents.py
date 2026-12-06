"""Which document a customer wants to send, read from their words.

Only the three operational documents the chat can take: passport, visa copy and
Emirates ID. "My ID" alone is not enough to tell, so the chat asks.
"""

import re
from typing import Literal, get_args

DocumentKind = Literal["passport", "visa-copy", "emirates-id"]
DOCUMENT_KINDS: tuple[DocumentKind, ...] = get_args(DocumentKind)
DOCUMENT_LABELS: dict[DocumentKind, str] = {
    "passport": "passport",
    "visa-copy": "visa copy",
    "emirates-id": "Emirates ID",
}
# Checked in this order: "my passport for the visa application" is a passport.
_NAMED: tuple[tuple[DocumentKind, re.Pattern[str]], ...] = (
    ("passport", re.compile(r"\bpassports?\b", re.IGNORECASE)),
    ("emirates-id", re.compile(r"\b(?:emirates\s*id|eid)\b", re.IGNORECASE)),
    ("visa-copy", re.compile(r"\bvisa\b", re.IGNORECASE)),
)
_NOUN = (
    r"(?:passports?|visa(?:\s+copy)?|emirates\s*id|eid|id|documents?|copy|scan|photo"
    r"|file|it|them)"
)
_OWNER = r"(?:my|the|a|an|her|his|their|our|this|that)"
_VERB = r"(?:upload|attach|send|submit|share|provide)\w*"
# A noun that is really a case word: "send my visa application" is not a document.
_NOT_A_DOCUMENT = r"(?!\s+(?:application|status|request|appointment))"
# "upload my passport", "send you a document", "attach it": a verb, then the document.
_SEND = re.compile(
    rf"\b{_VERB}\b(?:\s+(?:you|over|in|across))?(?:\s+{_OWNER})?(?:\s+\w+)?\s+{_NOUN}\b{_NOT_A_DOCUMENT}",
    re.IGNORECASE,
)
# "Did you send my visa?" asks about something BVS sends, not an upload.
_THEY_SEND = re.compile(
    r"\b(?:you|u|they|bvs|team)\s+(?:\w+\s+)?(?:send|sent|email|share)\w*\b",
    re.IGNORECASE,
)
# "here's my passport", "I have my passport ready".
_HANDING_OVER = re.compile(
    rf"\bhere(?:'s|’s|\s+is)\s+{_OWNER}\s+(?:\w+\s+)?{_NOUN}\b"
    rf"|\b(?:have|got)\s+{_OWNER}\s+(?:\w+\s+)?{_NOUN}\s+ready\b",
    re.IGNORECASE,
)
# "can I send it?", "could I upload?": asking permission to send, document or not.
_MAY_I = re.compile(
    rf"\b(?:can|could|may|should|do)\s+i\s+{_VERB}\b",
    re.IGNORECASE,
)
# "Which document should I upload?" asks what is needed; it does not send anything.
_WHAT_IS_NEEDED = re.compile(
    r"^\s*(?:which|what)\b.*\b(?:need|needed|missing|should|upload|send|required)\b",
    re.IGNORECASE,
)


def document_named(text: str) -> DocumentKind | None:
    """The document the text names, or None when it names none of the three."""
    return next((kind for kind, pattern in _NAMED if pattern.search(text)), None)


def blocker_document(blocker: str | None) -> DocumentKind | None:
    """The document an application's blocker ("passport copy") is waiting for."""
    return document_named(blocker) if blocker else None


def wants_to_send(text: str) -> bool:
    """The customer wants to send a document now, not ask which ones are needed."""
    if _WHAT_IS_NEEDED.search(text) or _THEY_SEND.search(text):
        return False
    return bool(_SEND.search(text) or _HANDING_OVER.search(text) or _MAY_I.search(text))
