"""Synthetic passport readings for the rule tests (no real people, no images)."""

from datetime import date

from app.documents.mrz import check_digit
from app.documents.passport_rules import PageReading, PrintedFields

TODAY = date(2026, 12, 5)
GOOD = PrintedFields(
    full_name="MARIA SANTOS",
    passport_number="ZZ0000046",
    nationality="Filipino",
    date_of_birth=date(1990, 4, 2),
    expiry_date=date(2032, 1, 31),
)


def mrz(
    surname: str = "SANTOS",
    given: str = "MARIA",
    number: str = "ZZ0000046",
    birth: str = "900402",
    expiry: str = "320131",
) -> tuple[str, str]:
    first = f"P<PHL{surname}<<{given.replace(' ', '<')}".ljust(44, "<")[:44]
    num = number.ljust(9, "<")
    body = (
        num
        + check_digit(num)
        + "PHL"
        + birth
        + check_digit(birth)
        + "F"
        + expiry
        + check_digit(expiry)
        + "<" * 14
        + "<"
    )
    return first, body + check_digit(body[0:10] + body[13:20] + body[21:43])


NO_MRZ = None


def page(printed: PrintedFields = GOOD, lines: tuple[str, str] | None | str = "clean"):
    """A passport page; by default with a clean MRZ matching GOOD."""
    return PageReading("passport", printed, mrz() if lines == "clean" else lines)
