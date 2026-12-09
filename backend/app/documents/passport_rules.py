"""Decide a passport from what Nova read. AI only reads; these rules decide.

Every passport is decided on its printed fields. The MRZ is a bonus: when it reads
cleanly (check digits pass) it must agree with the printed page.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Literal

from app.cases.names import within_one_edit
from app.documents.mrz import MrzPassport, read_loose, read_td3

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
Problem = Literal[
    "name_mismatch", "mrz_mismatch", "page_mismatch", "missing_number", "covered_fields"
]
Obstruction = Literal["covered", "unreadable"]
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

    def without(self, visibility: Mapping[str, Obstruction]) -> "PrintedFields":
        hidden = dict.fromkeys(name for name in REQUIRED if name in visibility)
        if "nationality" in hidden:
            hidden["nationality_code"] = None
        return replace(self, **hidden) if hidden else self

    def missing(self) -> tuple[str, ...]:
        return tuple(name for name in REQUIRED if not getattr(self, name))


@dataclass(frozen=True)
class PageReading:
    """What Nova saw on one uploaded file."""

    document_type: DocumentType
    printed: PrintedFields = PrintedFields()
    mrz: tuple[str, str] | None = None
    # The AI's own estimate per field ("high" | "medium" | "low"); never used to decide.
    confidence: Mapping[str, str] = field(default_factory=dict)
    visibility: Mapping[str, Obstruction] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.visibility:
            object.__setattr__(self, "printed", self.printed.without(self.visibility))
            object.__setattr__(
                self,
                "confidence",
                {
                    name: level
                    for name, level in self.confidence.items()
                    if name not in self.visibility
                },
            )
        if "mrz" in self.visibility:
            object.__setattr__(self, "mrz", None)


@dataclass(frozen=True)
class Verdict:
    outcome: Outcome
    problem: Problem | None = None
    # Short, value-free notes for staff (e.g. "Name differs from the case").
    notes: tuple[str, ...] = ()
    printed: PrintedFields = PrintedFields()
    mrz_checked: bool = False
    # Fields the MRZ proved and replaced: field -> what the AI read on the page.
    corrected: Mapping[str, str] = field(default_factory=dict)

    @property
    def unreadable_fields(self) -> tuple[str, ...]:
        prefix = "Not readable: "
        return tuple(
            note.removeprefix(prefix) for note in self.notes if note.startswith(prefix)
        )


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
    visibility = field_visibility(pages)
    printed = _merge(passport_pages).without(visibility)
    covered = tuple(
        _visibility_label(name)
        for name, status in visibility.items()
        if status == "covered"
    )
    unreadable = tuple(
        name for name in REQUIRED if visibility.get(name) == "unreadable"
    )
    if covered:
        notes = tuple(f"Covered: {name}" for name in covered)
        return Verdict(
            "problem", "covered_fields", (*notes, *_missing_notes(unreadable)), printed
        )
    if unreadable:
        return Verdict(
            "unreadable", notes=_missing_notes(printed.missing()), printed=printed
        )
    if not passport_pages:
        return Verdict("unreadable", notes=("Passport could not be read",))
    if _pages_disagree(passport_pages):
        return _problem("page_mismatch", "Pages show different details", printed)
    missing = printed.missing()
    if (
        missing
        and can_ask_back_page
        and set(missing) <= {"passport_number", "nationality"}
    ):
        return Verdict(
            "needs_back_page", notes=_missing_notes(missing), printed=printed
        )
    if set(missing) - {"passport_number"}:
        return Verdict("unreadable", notes=_missing_notes(missing), printed=printed)
    if "mrz" in visibility:
        passport_pages = [replace(page, mrz=None) for page in passport_pages]
    return _check(printed, passport_pages, case_owner, today)


def _check(
    printed: PrintedFields, pages: list[PageReading], case_owner: str, today: date
) -> Verdict:
    mrz = next(
        (m for m in (read_td3(page.mrz, today) for page in pages) if m is not None),
        None,
    )
    proof = mrz or next(
        (m for m in (read_loose(page.mrz, today) for page in pages) if m), None
    )
    printed, corrected = _corrected(printed, proof)
    verdict = _decide_on(printed, mrz, case_owner, today)
    if mrz is None and proof is not None and proof.verified:
        notes = tuple(
            "Passport code partly confirmed" if n == "Passport code not readable" else n
            for n in verdict.notes
        )
        verdict = replace(verdict, notes=notes)
    if not corrected:
        return verdict
    notes = verdict.notes + tuple(
        f"{CORRECTION_LABELS[name]} fixed from the passport code" for name in corrected
    )
    return replace(verdict, notes=notes, corrected=corrected)


# Fields with their own MRZ check digit: a proven value beats the AI's page reading.
CORRECTION_LABELS = {
    "passport_number": "Passport number",
    "date_of_birth": "Date of birth",
    "expiry_date": "Expiry date",
}


def _corrected(
    printed: PrintedFields, proof: MrzPassport | None
) -> tuple[PrintedFields, dict[str, str]]:
    """Replace page readings that a check-digit-proven MRZ field contradicts. Machine
    readers trust the MRZ the same way; the page value is kept for staff to see."""
    if proof is None:
        return printed, {}
    values = {
        "passport_number": proof.number,
        "date_of_birth": proof.date_of_birth,
        "expiry_date": proof.expiry_date,
    }
    wrong = [
        name
        for name in CORRECTION_LABELS
        if name in proof.verified and _field_check(name, proof, printed) == "differ"
    ]
    corrected = {name: str(getattr(printed, name)) for name in wrong}
    return replace(printed, **{name: values[name] for name in wrong}), corrected


def _decide_on(
    printed: PrintedFields, mrz: MrzPassport | None, case_owner: str, today: date
) -> Verdict:
    if mrz is not None and not _agrees(mrz, printed):
        return _problem(
            "mrz_mismatch", "Passport code differs from the printed page", printed, mrz
        )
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
    notes = (
        "All checks passed",
        "Passport code confirmed" if mrz else "Passport code not readable",
    )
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


# unverified: the lines could be made out but their check digits failed (a misread).
MrzStatus = Literal["passed", "unverified", "failed", "not_found"]
FieldCheck = Literal["match", "differ", "not_checked"]
EVIDENCE_FIELDS = (
    "full_name",
    "passport_number",
    "nationality",
    "date_of_birth",
    "expiry_date",
)


def _visibility_label(name: str) -> str:
    return "passport code" if name == "mrz" else name.replace("_", " ")


def field_visibility(pages: tuple[PageReading, ...]) -> dict[str, Obstruction]:
    affected = [
        (name, status)
        for page in pages
        if page.document_type in {"passport", "unreadable"}
        for name, status in page.visibility.items()
    ]
    # Keep a covered field blank even if another page supplies a candidate value.
    return dict(sorted(affected, key=lambda entry: entry[1] == "covered"))


def field_evidence(
    pages: list[PageReading], printed: PrintedFields, today: date
) -> dict[str, object]:
    """What staff can trust, per field: does it match the machine-readable lines? Marked
    "passed" when their check digits pass, "unverified" when the lines could only be
    made out loosely. Plus the AI's own confidence. Evidence only; never decides."""
    visibility = field_visibility(tuple(pages))
    lines = [page.mrz for page in pages if page.mrz and "mrz" not in visibility]
    mrz = next((m for m in (read_td3(ls, today) for ls in lines) if m), None)
    status: MrzStatus = "passed"
    if mrz is None:
        mrz = next((m for m in (read_loose(ls, today) for ls in lines) if m), None)
        status = "unverified" if mrz else ("failed" if lines else "not_found")
    confidence: dict[str, str] = {}
    for page in pages:
        for name, level in page.confidence.items():
            confidence.setdefault(name, level)
    return {
        "mrz": status,
        "fields": {name: _field_check(name, mrz, printed) for name in EVIDENCE_FIELDS},
        "verified": {
            name: mrz is not None and name in mrz.verified for name in EVIDENCE_FIELDS
        },
        "mrz_values": {
            name: value
            for name, value in _mrz_values(mrz).items()
            if name not in visibility
        },
        "check_failed": {
            name: mrz is not None and name in mrz.failed for name in CORRECTION_LABELS
        },
        "confidence": {
            name: level for name, level in confidence.items() if name not in visibility
        },
    }


def _mrz_values(mrz: MrzPassport | None) -> dict[str, str]:
    """What the MRZ says for each field, so staff can see which reading is right."""
    if mrz is None:
        return {}
    return {
        "full_name": f"{mrz.given_names} {mrz.surname}".strip(),
        "passport_number": mrz.number,
        "nationality": mrz.nationality,
        "date_of_birth": mrz.date_of_birth.isoformat(),
        "expiry_date": mrz.expiry_date.isoformat(),
    }


def _field_check(
    name: str, mrz: MrzPassport | None, printed: PrintedFields
) -> FieldCheck:
    if mrz is None:
        return "not_checked"
    if name == "full_name":
        if not printed.full_name:
            return "not_checked"
        mrz_name = f"{mrz.given_names} {mrz.surname}"
        return (
            "match" if passport_name_matches(mrz_name, printed.full_name) else "differ"
        )
    if name == "passport_number":
        if not printed.passport_number:
            return "not_checked"
        return "match" if _compact(printed.passport_number) == mrz.number else "differ"
    if name == "nationality":
        code = printed.nationality_code or _as_code(printed.nationality)
        if not code:
            return "not_checked"
        same = _country(_compact(code)) == _country(mrz.nationality)
        return "match" if same else "differ"
    value = getattr(printed, name)
    if value is None:
        return "not_checked"
    return "match" if value == getattr(mrz, name) else "differ"


# Countries whose passport code differs from their 3-letter code elsewhere.
_SHORT_COUNTRY_CODES = {"D": "DEU"}


def _country(code: str) -> str:
    return _SHORT_COUNTRY_CODES.get(code, code)


def _as_code(nationality: str | None) -> str | None:
    """A nationality printed as a 3-letter code ("USA") can be checked; a word can't."""
    if nationality and re.fullmatch(r"[A-Za-z]{3}", nationality.strip()):
        return nationality
    return None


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
