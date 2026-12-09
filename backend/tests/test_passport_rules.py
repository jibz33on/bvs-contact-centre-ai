"""Passport rules: AI reads, these decide. Printed fields decide; the MRZ is a bonus."""

from dataclasses import replace
from datetime import date

import pytest

from app.documents.mrz import read_td3
from app.documents.passport_rules import (
    PageReading,
    PrintedFields,
    decide,
    field_evidence,
    passport_name_matches,
)
from tests.passport_samples import GOOD, NO_MRZ, TODAY, mrz, page

pytestmark = pytest.mark.unit


def judge(*pages: PageReading, owner: str = "Maria Santos", can_ask: bool = False):
    return decide(pages, owner, TODAY, can_ask_back_page=can_ask)


def test_a_clean_passport_is_good_and_the_mrz_is_cross_checked() -> None:
    verdict = judge(page())

    assert verdict.outcome == "good"
    assert verdict.mrz_checked


def test_a_misread_mrz_is_ignored_not_flagged() -> None:
    first, second = mrz()
    garbled = second[:5] + "X" + second[6:]

    verdict = judge(page(lines=(first, garbled)))

    assert verdict.outcome == "good"
    assert not verdict.mrz_checked


def test_no_mrz_at_all_still_decides_on_the_printed_page() -> None:
    assert judge(PageReading("passport", GOOD, None)).outcome == "good"


def test_a_clean_mrz_date_corrects_a_misread_printed_date() -> None:
    verdict = judge(page(lines=mrz(expiry="330131")))

    assert verdict.outcome == "good"
    assert verdict.printed.expiry_date == date(2033, 1, 31)
    assert verdict.corrected == {"expiry_date": "2032-01-31"}  # what the page read
    assert "Expiry date fixed from the passport code" in verdict.notes


def test_a_clean_mrz_with_another_name_is_still_a_problem() -> None:
    verdict = judge(page(lines=mrz(surname="JONES")))

    assert (verdict.outcome, verdict.problem) == ("problem", "mrz_mismatch")


def test_shortened_mrz_fillers_are_restored() -> None:
    first, second = mrz()
    short = second[:28] + "<<<" + second[-1]

    assert read_td3((first, short), TODAY) is not None


def test_an_unused_optional_check_digit_may_be_zero() -> None:
    first, second = mrz()
    assert read_td3((first, second[:42] + "0" + second[43]), TODAY) is not None


def test_another_persons_passport_is_a_name_problem() -> None:
    verdict = judge(page(), owner="Aisha Khan")

    assert (verdict.outcome, verdict.problem) == ("problem", "name_mismatch")


def test_a_missing_number_is_a_problem_once_no_back_page_can_help() -> None:
    reading = page(replace(GOOD, passport_number=None))

    assert (judge(reading).outcome, judge(reading).problem) == (
        "problem",
        "missing_number",
    )


@pytest.mark.parametrize(
    "missing",
    [("passport_number",), ("nationality",), ("passport_number", "nationality")],
)
def test_one_page_asks_for_the_back_page_only_for_fields_it_can_show(missing) -> None:
    reading = page(replace(GOOD, **dict.fromkeys(missing)))

    assert judge(reading, can_ask=True).outcome == "needs_back_page"


@pytest.mark.parametrize(
    "missing",
    [
        ("date_of_birth",),
        ("expiry_date",),
        ("date_of_birth", "expiry_date"),
        ("full_name", "passport_number"),
    ],
)
def test_missing_photo_page_details_ask_for_a_clearer_photo(missing) -> None:
    reading = page(replace(GOOD, **dict.fromkeys(missing)), lines=None)

    verdict = judge(reading, can_ask=True)

    assert verdict.outcome == "unreadable"
    assert verdict.notes == tuple(
        f"Not readable: {name.replace('_', ' ')}" for name in missing
    )


def test_fields_are_taken_from_whichever_page_shows_them() -> None:
    front = page(replace(GOOD, passport_number=None), lines=None)
    back = PageReading("passport", PrintedFields(passport_number=GOOD.passport_number))

    assert judge(front, back).outcome == "good"


def test_details_still_missing_after_both_pages_is_unreadable() -> None:
    reading = page(replace(GOOD, date_of_birth=None))

    assert judge(reading).outcome == "unreadable"


@pytest.mark.parametrize(
    ("expiry", "note"),
    [(date(2026, 11, 30), "Expired"), (date(2027, 6, 4), "Expires within 6 months")],
)
def test_expired_or_short_validity_is_flagged(expiry: date, note: str) -> None:
    verdict = judge(page(replace(GOOD, expiry_date=expiry), lines=None))

    assert verdict.outcome == "expiring"
    assert verdict.notes == (note,)


def test_exactly_six_months_left_is_enough() -> None:
    verdict = judge(page(replace(GOOD, expiry_date=date(2027, 6, 5)), lines=None))

    assert verdict.outcome == "good"


@pytest.mark.parametrize("kind", ["visa", "emirates-id", "other"])
def test_a_page_that_is_not_a_passport_is_the_wrong_document(kind) -> None:
    verdict = judge(page(), PageReading(kind))

    assert verdict.outcome == "wrong_document"


def test_nothing_readable_is_unreadable() -> None:
    assert judge(PageReading("unreadable")).outcome == "unreadable"


@pytest.mark.parametrize(
    "on_passport",
    [
        "SANTOS, MARIA",
        "MARIA ELENA SANTOS",
        "Maria Santos Garcia",
        "MARlA SANTOS",
        "María Santos",
    ],
)
def test_real_world_name_formats_match(on_passport: str) -> None:
    assert passport_name_matches("Maria Santos", on_passport)


@pytest.mark.parametrize("on_passport", ["AISHA KHAN", "MARIA", "MARIO SANTAS"])
def test_a_different_person_does_not_match(on_passport: str) -> None:
    assert not passport_name_matches("Maria Santos", on_passport)


def test_pages_that_disagree_go_to_a_person() -> None:
    front = page(GOOD, NO_MRZ)
    back = PageReading("passport", replace(GOOD, passport_number="ZZ9999999"))

    verdict = judge(front, back)

    assert (verdict.outcome, verdict.problem) == ("problem", "page_mismatch")


def test_the_same_name_written_differently_is_not_a_disagreement() -> None:
    back = PageReading("passport", PrintedFields(full_name="SANTOS, MARIA"))

    assert judge(page(GOOD, NO_MRZ), back).outcome == "good"


def test_a_clean_mrz_with_another_country_code_is_a_mismatch() -> None:
    printed = replace(GOOD, nationality_code="IND")

    verdict = judge(page(printed))  # the clean MRZ says PHL

    assert (verdict.outcome, verdict.problem) == ("problem", "mrz_mismatch")


def test_a_matching_country_code_passes() -> None:
    assert judge(page(replace(GOOD, nationality_code="PHL"))).outcome == "good"


# Evidence for staff: each printed field checked against the MRZ, and the AI's own
# confidence passed through. Never changes the verdict.


def test_mrz_mismatch_still_counts_as_mrz_checked() -> None:
    verdict = judge(page(lines=mrz(surname="JONES")))

    assert verdict.mrz_checked


def test_every_field_that_matches_the_mrz_is_marked_match() -> None:
    evidence = field_evidence([page()], GOOD, TODAY)

    assert evidence["mrz"] == "passed"
    assert evidence["fields"] == {
        "full_name": "match",
        "passport_number": "match",
        "nationality": "not_checked",  # "Filipino" isn't a code; no printed code here
        "date_of_birth": "match",
        "expiry_date": "match",
    }


def test_a_field_that_differs_from_the_mrz_is_marked_differ() -> None:
    evidence = field_evidence([page(lines=mrz(expiry="330131"))], GOOD, TODAY)

    assert evidence["fields"]["expiry_date"] == "differ"
    assert evidence["fields"]["full_name"] == "match"


def test_a_printed_country_code_is_checked_against_the_mrz() -> None:
    printed = replace(GOOD, nationality_code="PHL")

    evidence = field_evidence([page(printed)], printed, TODAY)

    assert evidence["fields"]["nationality"] == "match"


def test_mrz_lines_that_fail_their_check_digits_are_only_unverified() -> None:
    first, second = mrz()
    garbled = (first, second[:5] + "X" + second[6:])

    evidence = field_evidence([page(lines=garbled)], GOOD, TODAY)

    assert evidence["mrz"] == "unverified"
    assert evidence["fields"]["passport_number"] == "differ"
    assert evidence["fields"]["date_of_birth"] == "match"


def test_no_mrz_lines_means_not_found() -> None:
    evidence = field_evidence([page(lines=None)], GOOD, TODAY)

    assert evidence["mrz"] == "not_found"
    assert set(evidence["fields"].values()) == {"not_checked"}


def test_a_field_not_read_is_not_checked_even_with_a_clean_mrz() -> None:
    printed = replace(GOOD, passport_number=None)

    evidence = field_evidence([page(printed)], printed, TODAY)

    assert evidence["fields"]["passport_number"] == "not_checked"


def test_the_ais_confidence_comes_from_the_first_page_that_gives_it() -> None:
    front = replace(page(), confidence={"full_name": "high"})
    back = replace(page(), confidence={"full_name": "low", "expiry_date": "medium"})

    evidence = field_evidence([front, back], GOOD, TODAY)

    assert evidence["confidence"] == {"full_name": "high", "expiry_date": "medium"}


# --- Code lines whose check digits fail: compared, but marked unverified ---

# How Nova copied a real photo's code lines: no check digits, fillers shortened.
NO_DIGITS = ("P<PHLSANTOS<<MARIA<<<<<<<<", "ZZ0000046PHL900402F320131<<<<<<02")


def test_code_lines_without_check_digits_are_compared_but_unverified():
    evidence = field_evidence([page(lines=NO_DIGITS)], GOOD, TODAY)
    assert evidence["mrz"] == "unverified"
    assert evidence["fields"] == {
        "full_name": "match",
        "passport_number": "match",
        "nationality": "not_checked",  # printed as a word, not a code
        "date_of_birth": "match",
        "expiry_date": "match",
    }


def test_an_unverified_line_still_shows_a_differing_field():
    printed = replace(GOOD, passport_number="ZZ0000047", nationality_code="PHL")
    evidence = field_evidence([page(printed, lines=NO_DIGITS)], printed, TODAY)
    assert evidence["fields"]["passport_number"] == "differ"
    assert evidence["fields"]["nationality"] == "match"


def test_check_digits_present_but_with_a_misread_still_compare_loosely():
    first, second = mrz()
    misread = (first, second[:-1] + str((int(second[-1]) + 1) % 10))
    evidence = field_evidence([page(lines=misread)], GOOD, TODAY)
    assert evidence["mrz"] == "unverified"
    assert evidence["fields"]["date_of_birth"] == "match"


def test_code_lines_too_garbled_to_parse_check_nothing():
    evidence = field_evidence([page(lines=("P<PHL", "NOT A CODE LINE"))], GOOD, TODAY)
    assert evidence["mrz"] == "failed"
    assert set(evidence["fields"].values()) == {"not_checked"}


def test_clean_code_lines_still_pass_and_never_count_as_unverified():
    assert field_evidence([page()], GOOD, TODAY)["mrz"] == "passed"


# --- Each MRZ field has its own check digit: one slip elsewhere doesn't spoil it ---


def _slipped(**changes) -> tuple[str, str]:
    """GOOD's MRZ as Nova really copied one: an 8 read as B in the birth date, the
    filler after P dropped, and one character of the optional data lost."""
    first, second = mrz(**changes)
    return (
        first.replace("P<", "P", 1),
        second[:13] + "B" + second[14:40] + second[41:],
    )


def test_fields_with_a_passing_own_check_digit_are_verified():
    evidence = field_evidence([page(lines=_slipped(birth="800402"))], GOOD, TODAY)
    assert evidence["mrz"] == "unverified"
    assert evidence["verified"] == {
        "passport_number": True,
        "date_of_birth": True,  # B read back as 8, and its check digit passes
        "expiry_date": True,
        "full_name": False,
        "nationality": False,
    }


def test_a_proven_mrz_expiry_corrects_a_misread_printed_year():
    # Printed year misread (2022) next to the issue date; the MRZ expiry 2032 is
    # proven by its own check digit though the line has a slip elsewhere.
    printed = replace(GOOD, expiry_date=date(2022, 1, 31))
    verdict = decide((page(printed, lines=_slipped()),), "Maria Santos", TODAY, False)
    assert verdict.outcome == "good"
    assert verdict.printed.expiry_date == date(2032, 1, 31)
    assert verdict.corrected == {"expiry_date": "2022-01-31"}
    assert "Passport code partly confirmed" in verdict.notes
    assert "Passport code not readable" not in verdict.notes
    evidence = field_evidence([page(printed, lines=_slipped())], verdict.printed, TODAY)
    assert evidence["fields"]["expiry_date"] == "match"
    assert evidence["verified"]["expiry_date"]


def test_an_unproven_mrz_date_never_corrects_the_page():
    # The slipped birth date (B read as 8) fails its own check digit: not used.
    verdict = decide((page(lines=_slipped()),), "Maria Santos", TODAY, False)
    assert verdict.printed.date_of_birth == GOOD.date_of_birth
    assert "date_of_birth" not in verdict.corrected


def test_an_mrz_field_whose_own_check_digit_fails_never_decides():
    first, second = _slipped()
    wrong_digit = str((int(second[27]) + 1) % 10)
    lines = (first, second[:27] + wrong_digit + second[28:])
    printed = replace(GOOD, expiry_date=date(2022, 1, 31))
    verdict = decide((page(printed, lines=lines),), "Maria Santos", TODAY, False)
    assert verdict.outcome == "expiring"  # the printed page alone decides


def test_evidence_carries_what_the_mrz_says_for_each_field():
    printed = replace(GOOD, expiry_date=date(2022, 1, 31))
    evidence = field_evidence([page(printed, lines=_slipped())], printed, TODAY)
    assert evidence["mrz_values"] == {
        "full_name": "MARIA SANTOS",
        "passport_number": "ZZ0000046",
        "nationality": "PHL",
        "date_of_birth": "1980-04-02",  # the slipped 9 -> B -> 8, unverified
        "expiry_date": "2032-01-31",
    }


def test_no_mrz_means_no_mrz_values():
    assert field_evidence([page(lines=None)], GOOD, TODAY)["mrz_values"] == {}


def test_fields_keep_their_own_check_digit_when_another_is_dropped():
    # As Nova copied a UK specimen: the birth date's check digit is missing, which
    # shifts every later position, but the number and expiry digits are still there.
    first, second = mrz()
    dropped = (first, second[:19] + second[20:])
    printed = replace(GOOD, passport_number="ZZ00000046")  # an extra 0 on the page
    verdict = decide((page(printed, lines=dropped),), "Maria Santos", TODAY, False)
    assert verdict.printed.passport_number == "ZZ0000046"
    assert verdict.corrected == {"passport_number": "ZZ00000046"}
    evidence = field_evidence([page(lines=dropped)], verdict.printed, TODAY)
    assert evidence["verified"]["passport_number"]
    assert evidence["verified"]["expiry_date"]
    assert not evidence["verified"]["date_of_birth"]  # its check digit is gone


# --- German passports: the country code is "D", padded to "D<<" ---

GERMAN = PrintedFields(
    full_name="GERON KITZMANN",
    passport_number="C96V52L8P",  # 8 misread as 6, as Nova did
    nationality="DEUTSCH",
    nationality_code="DEU",
    date_of_birth=date(1995, 11, 8),
    expiry_date=date(2029, 6, 18),
)
GERMAN_LINE_1 = "P<D<<KITZMANN<<GERON<<<<<<<<<<<<<<<<<<<<<<<"


@pytest.mark.parametrize(
    "line_2",
    [
        "C96V52L8P9D<9511084M2906184<<<<<<<<<8",  # filler shortened: D<
        "C96V52L8P<9DEU9511084M2906184<<<<<<",  # stray < and DEU for D
    ],
)
def test_a_german_code_line_as_nova_copies_it_is_still_read(line_2):
    lines = (GERMAN_LINE_1, line_2)
    evidence = field_evidence([page(GERMAN, lines=lines)], GERMAN, TODAY)
    assert evidence["mrz"] == "unverified"
    assert evidence["verified"]["date_of_birth"] and evidence["verified"]["expiry_date"]
    assert evidence["fields"]["nationality"] == "match"  # D and DEU are Germany
    assert evidence["fields"]["full_name"] == "match"


def test_a_failing_check_digit_is_reported_as_a_likely_misread():
    lines = (GERMAN_LINE_1, "C96V52L8P9D<9511084M2906184<<<<<<<<<8")
    evidence = field_evidence([page(GERMAN, lines=lines)], GERMAN, TODAY)
    # The digit 9 proves C98V52L8P; the C96V52L8P read fails it.
    assert evidence["check_failed"] == {
        "passport_number": True,
        "date_of_birth": False,
        "expiry_date": False,
    }
    assert not evidence["verified"]["passport_number"]


def test_names_with_a_single_filler_between_them_still_split():
    lines = ("PINDKUNJUMON<JIBIN<<<<<<<<<<<<", mrz(number="C1925085")[1])
    evidence = field_evidence([page(lines=lines)], GOOD, TODAY)
    assert evidence["mrz_values"]["full_name"] == "JIBIN KUNJUMON"
