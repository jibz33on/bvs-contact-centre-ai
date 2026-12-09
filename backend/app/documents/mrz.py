"""Passport machine-readable zone (MRZ), ICAO 9303 TD3: two lines of 44 characters.

Nova reads the printed page well but often drops or swaps MRZ characters, so the MRZ is
a bonus check: only a reading whose check digits all pass is used to decide. A loose
reading (read_loose) is shown to staff as unverified evidence only. Check digits prove
the line was copied exactly; they don't prove the passport is genuine.
"""

import re
from dataclasses import dataclass
from datetime import date

LINE_LENGTH = 44
OPTIONAL = slice(28, 42)  # personal number: often unused, so all "<"
_WEIGHTS = (7, 3, 1)


def check_digit(value: str) -> str:
    total = 0
    for index, char in enumerate(value):
        if char.isdigit():
            number = int(char)
        elif "A" <= char <= "Z":
            number = ord(char) - 55  # A=10 ... Z=35
        else:
            number = 0  # "<" filler
        total += number * _WEIGHTS[index % 3]
    return str(total % 10)


@dataclass(frozen=True)
class MrzPassport:
    surname: str
    given_names: str
    number: str
    nationality: str
    date_of_birth: date
    expiry_date: date
    # Fields proven by a check digit: all of them for a clean reading; for a loose one,
    # only those whose own check digit passes.
    verified: frozenset[str] = frozenset(
        {"full_name", "passport_number", "nationality", "date_of_birth", "expiry_date"}
    )
    # Fields whose own check digit is there but doesn't match: most likely misread.
    failed: frozenset[str] = frozenset()


def read_td3(lines: tuple[str, str] | None, today: date) -> MrzPassport | None:
    """The MRZ, or None when it isn't a clean TD3 reading (a misread is ignored)."""
    if not lines:
        return None
    first, second = (line.replace(" ", "").upper() for line in lines)
    second = _restore_optional_fillers(second)
    if not first.startswith("P") or len(second) != LINE_LENGTH:
        return None
    if not _digits_pass(second):
        return None
    birth = _date(second[13:19], today, is_expiry=False)
    expiry = _date(second[21:27], today, is_expiry=True)
    if birth is None or expiry is None:
        return None
    surname, given = _split_names(first, second[10:13].replace("<", ""))
    return MrzPassport(
        surname=surname,
        given_names=given,
        number=second[0:9].replace("<", ""),
        nationality=second[10:13].replace("<", ""),
        date_of_birth=birth,
        expiry_date=expiry,
    )


# Line 2 as an AI often copies it from a photo: check digits and fillers may be missing.
# The number is always 9 characters (padded with <); each check digit is optional.
_LOOSE_LINE_2 = re.compile(
    r"^(?P<number>[A-Z0-9<]{9})<?(?P<number_digit>\d)?(?P<nationality>[A-Z]{1,3}<{0,2})"
    r"(?P<birth>\d{6})(?P<birth_digit>\d)?[MFX<](?P<expiry>\d{6})(?P<expiry_digit>\d)?"
)


# Letters an AI often reads in place of digits; applied only where a digit must be.
_AS_DIGIT = str.maketrans("OQDILSZBG", "000115286")


def read_loose(lines: tuple[str, str] | None, today: date) -> MrzPassport | None:
    """The MRZ when the line as a whole fails its check digits. A field whose own
    check digit still passes is marked verified; the rest are unverified evidence for
    staff. None when the lines can't be made out."""
    if not lines:
        return None
    first, second = (line.replace(" ", "").upper() for line in lines)
    if not first.startswith("P") or len(first) < 6:
        return None
    return _by_position(first, second, today) or _by_pattern(first, second, today)


def _by_position(first: str, second: str, today: date) -> MrzPassport | None:
    """The start of line 2 copied in place (slips are usually in the fillers after it):
    each field and its check digit sit at fixed positions."""
    if len(second) < 28 or second[20] not in "MFX<":
        return None
    if not _COUNTRY.fullmatch(second[10:13]):
        return None
    number, birth, expiry = second[0:9], _digits(second[13:19]), _digits(second[21:27])
    birth_day = _date(birth, today, is_expiry=False)
    expiry_day = _date(expiry, today, is_expiry=True)
    if birth_day is None or expiry_day is None:
        return None
    digits = {
        "passport_number": (_digits(second[9]), number),
        "date_of_birth": (_digits(second[19]), birth),
        "expiry_date": (_digits(second[27]), expiry),
    }
    return _passport(first, second[10:13], number, birth_day, expiry_day, digits)


def _by_pattern(first: str, second: str, today: date) -> MrzPassport | None:
    """Some check digits dropped, which shifts every later position: find the fields
    by shape instead. Each field whose own check digit is still there is proven."""
    found = _LOOSE_LINE_2.match(second)
    if found is None:
        return None
    birth = _date(found["birth"], today, is_expiry=False)
    expiry = _date(found["expiry"], today, is_expiry=True)
    if birth is None or expiry is None:
        return None
    digits = {
        "passport_number": (found["number_digit"], found["number"]),
        "date_of_birth": (found["birth_digit"], found["birth"]),
        "expiry_date": (found["expiry_digit"], found["expiry"]),
    }
    return _passport(
        first, found["nationality"], found["number"], birth, expiry, digits
    )


# A country is 1-3 letters padded with < to three: "GBR", or "D<<" for Germany.
_COUNTRY = re.compile(r"[A-Z]{1,3}<{0,2}")


def _passport(
    first: str,
    nationality: str,
    number: str,
    birth: date,
    expiry: date,
    digits: dict[str, tuple[str | None, str]],
) -> MrzPassport:
    """digits: field -> (its check digit as copied, or None if dropped; the value)."""
    proven = {n for n, (d, value) in digits.items() if d == check_digit(value)}
    failed = {n for n, (d, value) in digits.items() if d and d != check_digit(value)}
    surname, given = _split_names(first, nationality.replace("<", ""))
    return MrzPassport(
        surname=surname,
        given_names=given,
        number=number.replace("<", ""),
        nationality=nationality.replace("<", ""),
        date_of_birth=birth,
        expiry_date=expiry,
        verified=frozenset(proven),
        failed=frozenset(failed),
    )


def _split_names(first: str, nationality: str) -> tuple[str, str]:
    """(surname, given names): split at "<<", or at the first "<" when Nova copied the
    double filler as one."""
    names = _names(first, nationality).rstrip("<")  # the padding isn't a separator
    surname, separator, given = names.partition("<<")
    if not separator:
        surname, _, given = names.partition("<")
    return surname.replace("<", " ").strip(), given.replace("<", " ").strip()


def _names(first: str, nationality: str) -> str:
    """Line 1 after "P", the type filler and the country, however Nova shortened it:
    "P<UTO...", "PUTO..." (filler dropped) or "P<D<..." (Germany, padding shortened)."""
    rest = first[2:] if first[1] == "<" else first[1:]
    if nationality and rest.startswith(nationality):
        rest = rest[len(nationality) :]
    elif short := re.match(r"[A-Z]{1,2}<", rest):
        rest = rest[short.end() :]
    else:
        rest = rest[3:]
    return rest.lstrip("<")


def _digits(value: str) -> str:
    return value.translate(_AS_DIGIT)


def _restore_optional_fillers(line: str) -> str:
    """Readers often shorten the run of "<" in the unused personal-number field; it has
    a fixed place, so put it back. Anything else misread still fails the check digits."""
    if len(line) < LINE_LENGTH and len(line) > 29 and not line[28:-1].strip("<"):
        return line[:28] + "<" * 15 + line[-1]
    return line


def _digits_pass(line: str) -> bool:
    optional = line[OPTIONAL]
    optional_ok = (
        line[42] in ("<", "0")
        if not optional.strip("<")
        else line[42] == check_digit(optional)
    )
    composite = line[0:10] + line[13:20] + line[21:43]
    return (
        line[9] == check_digit(line[0:9])
        and line[19] == check_digit(line[13:19])
        and line[27] == check_digit(line[21:27])
        and optional_ok
        and line[43] == check_digit(composite)
    )


def _date(value: str, today: date, is_expiry: bool) -> date | None:
    if not value.isdigit():
        return None
    year, month, day = int(value[0:2]), int(value[2:4]), int(value[4:6])
    century = 2000 if is_expiry or year <= today.year % 100 else 1900
    try:
        return date(century + year, month, day)
    except ValueError:
        return None
