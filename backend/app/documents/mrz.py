"""Passport machine-readable zone (MRZ), ICAO 9303 TD3: two lines of 44 characters.

Nova reads the printed page well but often drops or swaps MRZ characters, so the MRZ is
a bonus check: only a reading whose check digits all pass is used. Check digits prove
the line was copied exactly; they don't prove the passport is genuine.
"""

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
    surname, _, given = first[5:].partition("<<")
    return MrzPassport(
        surname=surname.replace("<", " ").strip(),
        given_names=given.replace("<", " ").strip(),
        number=second[0:9].replace("<", ""),
        nationality=second[10:13].replace("<", ""),
        date_of_birth=birth,
        expiry_date=expiry,
    )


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
