"""Decide a passport from what Nova read. AI only reads; these rules decide.

Every passport is decided on its printed fields. The MRZ is a bonus: when it reads
cleanly (check digits pass) it must agree with the printed page.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.cases.names import within_one_edit
from app.documents.mrz import MrzPassport, read_td3

DocumentType = Literal["passport", "visa", "emirates-id", "other", "unreadable"]
Outcome = Literal[
    "good",
    "needs_back_page",
    "unreadable",
    "wrong_document",
    "expiring",
    "problem",
    "not_checked",
]
Problem = Literal["name_mismatch", "mrz_mismatch", "page_mismatch", "missing_number"]
REQUIRED = (
    "full_name",
    "passport_number",
    "nationality",
    "date_of_birth",
    "expiry_date",
)
MIN_VALID_MONTHS = 6
MIN_FORGIVING_LENGTH = 4


@dataclass(frozen=True)
class PrintedFields:
    full_name: str | None = None
    passport_number: str | None = None
    nationality: str | None = None
    date_of_birth: date | None = None
    expiry_date: date | None = None
    # The 3-letter country code printed on the photo page ("PAK"), when there is one.
    nationality_code: str | None = None

    def missing(self) -> tuple[str, ...]:
        return tuple(name for name in REQUIRED if not getattr(self, name))


@dataclass(frozen=True)
class PageReading:
    """What Nova saw on one uploaded file."""

    document_type: DocumentType
    printed: PrintedFields = PrintedFields()
    mrz: tuple[str, str] | None = None


@dataclass(frozen=True)
class Verdict:
    outcome: Outcome
    problem: Problem | None = None
    # Short, value-free notes for staff (e.g. "Name differs from the case").
    notes: tuple[str, ...] = ()
    printed: PrintedFields = PrintedFields()
    mrz_checked: bool = False


NOT_CHECKED = Verdict("not_checked", notes=("Not checked automatically",))


def decide(
    pages: tuple[PageReading, ...],
    case_owner: str,
    today: date,
    can_ask_back_page: bool,
) -> Verdict:
    kinds = {page.document_type for page in pages}
    if kinds & {"visa", "emirates-id", "other"}:
        return Verdict("wrong_document", notes=("Not a passport page",))
    passport_pages = [page for page in pages if page.document_type == "passport"]
    if not passport_pages:
        return Verdict("unreadable", notes=("Passport could not be read",))
    printed = _merge(passport_pages)
    if _pages_disagree(passport_pages):
        return _problem("page_mismatch", "Pages show different details", printed)
    missing = printed.missing()
    if missing and can_ask_back_page:
        return Verdict(
            "needs_back_page", notes=_missing_notes(missing), printed=printed
        )
    if set(missing) - {"passport_number"}:
        return Verdict("unreadable", notes=_missing_notes(missing), printed=printed)
    return _check(printed, passport_pages, case_owner, today)


def _check(
    printed: PrintedFields, pages: list[PageReading], case_owner: str, today: date
) -> Verdict:
    mrz = next(
        (m for m in (read_td3(page.mrz, today) for page in pages) if m is not None),
        None,
    )
    if mrz is not None and not _agrees(mrz, printed):
        return _problem("mrz_mismatch", "MRZ differs from the printed page", printed)
    if not passport_name_matches(case_owner, printed.full_name or ""):
        return _problem("name_mismatch", "Name differs from the case", printed, mrz)
    if printed.passport_number is None:
        return _problem("missing_number", "Passport number not printed", printed, mrz)
    expiry = printed.expiry_date or today  # always present here: missing is unreadable
    if expiry < _months_after(today, MIN_VALID_MONTHS):
        note = "Expired" if expiry < today else "Expires within 6 months"
        return Verdict(
            "expiring", notes=(note,), printed=printed, mrz_checked=bool(mrz)
        )
    notes = ("All checks passed", "MRZ matches" if mrz else "MRZ not readable")
    return Verdict("good", notes=notes, printed=printed, mrz_checked=bool(mrz))


def _problem(
    problem: Problem, note: str, printed: PrintedFields, mrz: MrzPassport | None = None
) -> Verdict:
    return Verdict(
        "problem", problem, (note,), printed=printed, mrz_checked=mrz is not None
    )


def _merge(pages: list[PageReading]) -> PrintedFields:
    """Each field from the first page that shows it (countries print them differently)."""
    merged = {}
    for name in vars(PrintedFields()):
        merged[name] = next(
            (getattr(p.printed, name) for p in pages if getattr(p.printed, name)), None
        )
    return PrintedFields(**merged)


def _pages_disagree(pages: list[PageReading]) -> bool:
    """Two pages showing the same field with different values: the back page may be
    from another passport, so a person looks."""
    for name in vars(PrintedFields()):
        values = [getattr(p.printed, name) for p in pages if getattr(p.printed, name)]
        if any(not _same(name, values[0], other) for other in values[1:]):
            return True
    return False


def _same(name: str, first: object, other: object) -> bool:
    if name == "full_name":
        return passport_name_matches(str(first), str(other)) or passport_name_matches(
            str(other), str(first)
        )
    if isinstance(first, str) and isinstance(other, str):
        return _compact(first) == _compact(other)
    return first == other


def _missing_notes(missing: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"Not readable: {name.replace('_', ' ')}" for name in missing)


def _agrees(mrz: MrzPassport, printed: PrintedFields) -> bool:
    number = _compact(printed.passport_number) if printed.passport_number else None
    code = _compact(printed.nationality_code) if printed.nationality_code else None
    return (
        (number is None or number == mrz.number)
        and (code is None or code == mrz.nationality)
        and printed.date_of_birth == mrz.date_of_birth
        and printed.expiry_date == mrz.expiry_date
        and passport_name_matches(
            f"{mrz.given_names} {mrz.surname}", printed.full_name or ""
        )
    )


def _compact(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def _months_after(day: date, months: int) -> date:
    month = day.month - 1 + months
    year, month = day.year + month // 12, month % 12 + 1
    for last in (31, 30, 29, 28):
        try:
            return date(year, month, min(day.day, last))
        except ValueError:
            continue
    raise ValueError(day)


def _words(name: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", name)
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.findall(r"[a-z]+", plain.casefold())


def passport_name_matches(expected: str, on_passport: str) -> bool:
    """Forgiving: order, capitals, accents and extra names don't matter, and one word
    may be one letter off. Every word of the expected name must be on the passport."""
    found = _words(on_passport)
    wanted = _words(expected)
    if not wanted or not found:
        return False
    slips = 0
    for word in wanted:
        if word in found:
            continue
        close = len(word) >= MIN_FORGIVING_LENGTH and any(
            within_one_edit(word, other) for other in found
        )
        if not close:
            return False
        slips += 1
    return slips <= 1
