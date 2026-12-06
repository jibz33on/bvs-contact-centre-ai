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
# "I've got the passport copy, where does it go?": an upload when a document is named.
_WHERE_DOES_IT_GO = re.compile(
    r"\bwhere\s+(?:does|do|should|can|shall)\s+(?:it|i|this|they|that)\s+"
    r"(?:go|put|send|upload|attach|submit|leave)\b"
    rf"|\bhow\s+(?:do|can|should)\s+i\s+{_VERB}\b",
    re.IGNORECASE,
)
# "I don't want to upload my passport", "I won't send it now".
_DECLINE = re.compile(
    r"\b(?:don'?t|don’t|do\s+not|won'?t|won’t|will\s+not|not\s+going\s+to)\s+"
    rf"(?:\w+\s+){{0,2}}?{_VERB}\b",
    re.IGNORECASE,
)
# A short "no" to "Which document would you like to upload?".
_SHORT_NO = re.compile(
    r"^\s*(?:no|nope|nah|not\s+now|no\s+thanks?(?:\s+you)?|never\s*mind|cancel"
    r"|maybe\s+later|later)\s*[.!]*\s*$",
    re.IGNORECASE,
)
# Documents people may try to send that the chat can't take yet.
_OTHER_DOCUMENT = re.compile(
    r"\b(?:driv\w*\s+licen[cs]e|licen[cs]e|degree|diploma|certificate|transcripts?"
    r"|bank\s+statement|payslips?|salary|tenancy|ejari|noc|birth|marriage|cv|resume"
    r")\b",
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
    if _WHAT_IS_NEEDED.search(text) or _THEY_SEND.search(text) or _DECLINE.search(text):
        return False
    if _WHERE_DOES_IT_GO.search(text) and document_named(text):
        return True
    return bool(_SEND.search(text) or _HANDING_OVER.search(text) or _MAY_I.search(text))


def declines_upload(text: str, is_asked: bool) -> bool:
    """ "I don't want to upload it", or a short "no" when the chat just asked which
    document to upload."""
    return bool(_DECLINE.search(text) or (is_asked and _SHORT_NO.search(text)))


def other_document_named(text: str) -> bool:
    """The customer names a document the chat can't take, and none it can."""
    return document_named(text) is None and bool(_OTHER_DOCUMENT.search(text))
