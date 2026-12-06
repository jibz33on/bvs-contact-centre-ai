"""Passport rules: AI reads, these decide. Printed fields decide; the MRZ is a bonus."""

from dataclasses import replace
from datetime import date

import pytest

from app.documents.mrz import read_td3
from app.documents.passport_rules import (
    PageReading,
    PrintedFields,
    decide,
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


def test_a_clean_mrz_that_disagrees_with_the_page_is_a_high_problem() -> None:
    verdict = judge(page(lines=mrz(expiry="330131")))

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


def test_one_page_with_missing_fields_asks_for_the_back_page_first() -> None:
    reading = page(replace(GOOD, expiry_date=None))

    assert judge(reading, can_ask=True).outcome == "needs_back_page"


def test_fields_are_taken_from_whichever_page_shows_them() -> None:
    front = page(replace(GOOD, expiry_date=None), lines=None)
    back = PageReading("passport", PrintedFields(expiry_date=GOOD.expiry_date))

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
