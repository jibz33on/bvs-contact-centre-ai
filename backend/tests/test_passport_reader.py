"""The Nova reader: one labelled call, a reading per file, and any failure is ReadFailed."""

import json
from datetime import date
from io import BytesIO

import pytest
from botocore.exceptions import ReadTimeoutError
from PIL import Image

from app.documents.passport_reader import (
    MAX_IMAGE_SIDE,
    PROMPT,
    NovaPassportReader,
    ReadableFile,
    ReadFailed,
)
from tests import document_files as files

pytestmark = pytest.mark.unit
PHOTO = ReadableFile("jpeg", files.jpeg())
SCAN = ReadableFile("pdf", files.pdf())


class FakeNova:
    def __init__(self, reply: object = None, error: Exception | None = None) -> None:
        self.reply, self.error, self.requests = reply, error, []

    def converse(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        text = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return {"output": {"message": {"content": [{"text": text}]}}, "usage": {}}


def read(nova: FakeNova, *upload: ReadableFile):
    return NovaPassportReader(nova, "amazon.nova-pro-v1:0").read(upload)


def test_each_file_gets_its_own_reading_in_order() -> None:
    nova = FakeNova(
        {
            "files": [
                {"file": 2, "document_type": "emirates-id"},
                {
                    "file": 1,
                    "document_type": "passport",
                    "full_name": "MARIA  SANTOS",
                    "expiry_date": "2032-01-31",
                    "date_of_birth": "31/12/1990",
                    "mrz_line_1": "P<PHL",
                    "mrz_line_2": "ZZ",
                },
            ]
        }
    )

    front, back = read(nova, PHOTO, SCAN)

    assert front.document_type == "passport"
    assert front.printed.full_name == "MARIA SANTOS"
    assert front.printed.expiry_date == date(2032, 1, 31)
    assert front.printed.date_of_birth is None  # not ISO: not read, no guessing
    assert front.mrz == ("P<PHL", "ZZ")
    assert back.document_type == "emirates-id"


def test_files_are_labelled_and_pdfs_sent_as_documents() -> None:
    nova = FakeNova({"files": []})

    read(nova, PHOTO, SCAN)

    content = nova.requests[0]["messages"][0]["content"]
    assert [b.get("text") for b in content[:1]] == ["File 1:"]
    assert "image" in content[1] and content[3]["document"]["format"] == "pdf"
    assert nova.requests[0]["inferenceConfig"]["temperature"] == 0


def test_a_file_nova_skipped_counts_as_unreadable() -> None:
    (page,) = read(FakeNova({"files": []}), PHOTO)

    assert page.document_type == "unreadable"


def test_an_unknown_document_type_counts_as_other() -> None:
    (page,) = read(
        FakeNova({"files": [{"file": 1, "document_type": "receipt"}]}), PHOTO
    )

    assert page.document_type == "other"


@pytest.mark.parametrize("reply", ["sorry, I can't", '{"files": "nope"}'])
def test_a_reply_that_is_not_the_agreed_json_fails(reply: str) -> None:
    with pytest.raises(ReadFailed):
        read(FakeNova(reply), PHOTO)


def test_a_timeout_fails_cleanly() -> None:
    with pytest.raises(ReadFailed):
        read(FakeNova(error=ReadTimeoutError(endpoint_url="x")), PHOTO)


def test_a_huge_photo_is_shrunk_before_sending() -> None:
    big = BytesIO()
    Image.new("RGB", (MAX_IMAGE_SIDE + 1000, 100), "white").save(big, "PNG")
    nova = FakeNova({"files": []})

    read(nova, ReadableFile("png", big.getvalue()))

    sent = nova.requests[0]["messages"][0]["content"][1]["image"]
    assert sent["format"] == "jpeg"
    assert max(Image.open(BytesIO(sent["source"]["bytes"])).size) <= MAX_IMAGE_SIDE


def _sideways_phone_photo(width: int) -> bytes:
    """Stored landscape with the EXIF tag "rotate 90° to view" (6), as phones do."""
    photo = Image.new("RGB", (width, width // 2), "white")
    exif = photo.getexif()
    exif[0x0112] = 6
    out = BytesIO()
    photo.save(out, "JPEG", exif=exif)
    return out.getvalue()


def _sent_image(nova: "FakeNova") -> Image.Image:
    sent = nova.requests[0]["messages"][0]["content"][1]["image"]
    return Image.open(BytesIO(sent["source"]["bytes"]))


@pytest.mark.parametrize("width", [400, MAX_IMAGE_SIDE + 1000])
def test_a_phone_photo_is_sent_upright(width: int) -> None:
    nova = FakeNova({"files": []})

    read(nova, ReadableFile("jpeg", _sideways_phone_photo(width)))

    sent = _sent_image(nova)
    assert sent.height > sent.width  # turned, not just tagged
    assert sent.getexif().get(0x0112) in (None, 1)


# Real passports: Nova's JSON doesn't always match the requested types exactly.
# One odd field must never throw away a whole reading (the 9 Dec live failure).


def test_an_all_digit_passport_number_sent_as_a_number_is_kept_as_text() -> None:
    nova = FakeNova(
        {
            "files": [
                {"file": 1, "document_type": "passport", "passport_number": 963545637}
            ]
        }
    )

    (page,) = read(nova, PHOTO)

    assert page.printed.passport_number == "963545637"


def test_a_name_sent_as_a_list_of_words_is_joined() -> None:
    nova = FakeNova(
        {
            "files": [
                {"file": 1, "document_type": "passport", "full_name": ["JOHN", "DOE"]}
            ]
        }
    )

    (page,) = read(nova, PHOTO)

    assert page.printed.full_name == "JOHN DOE"


def test_one_file_reply_without_the_files_wrapper_is_read_as_file_1() -> None:
    nova = FakeNova({"document_type": "passport", "nationality": "USA"})

    (page,) = read(nova, PHOTO)

    assert page.document_type == "passport"
    assert page.printed.nationality == "USA"


def test_a_field_of_an_unusable_type_becomes_not_read_not_a_failure() -> None:
    nova = FakeNova(
        {"files": [{"file": 1, "document_type": "passport", "nationality": {"x": 1}}]}
    )

    (page,) = read(nova, PHOTO)

    assert page.document_type == "passport"
    assert page.printed.nationality is None


def test_the_ais_own_confidence_per_field_is_kept() -> None:
    nova = FakeNova(
        {
            "files": [
                {
                    "file": 1,
                    "document_type": "passport",
                    "confidence": {
                        "full_name": "high",
                        "passport_number": "LOW",
                        "expiry_date": "sure",
                    },
                }
            ]
        }
    )

    (page,) = read(nova, PHOTO)

    assert page.confidence == {"full_name": "high", "passport_number": "low"}


def test_missing_or_odd_confidence_is_ignored() -> None:
    nova = FakeNova(
        {"files": [{"file": 1, "document_type": "passport", "confidence": "high"}]}
    )

    (page,) = read(nova, PHOTO)

    assert page.confidence == {}


def test_the_prompt_asks_for_confidence_per_field() -> None:
    nova = FakeNova({"files": []})

    read(nova, PHOTO)

    prompt = nova.requests[0]["messages"][0]["content"][-1]["text"]
    assert '"confidence"' in prompt


def _one_file(**fields: object) -> FakeNova:
    return FakeNova({"files": [{"file": 1, "document_type": "passport", **fields}]})


def test_the_name_is_built_from_the_surname_and_given_names_fields() -> None:
    nova = _one_file(
        surname="UK ETD SPECIMEN ADULT",
        given_names="ANGELA ZOE",
        full_name="ANGELA ZOE",
    )

    (page,) = read(nova, PHOTO)

    assert page.printed.full_name == "ANGELA ZOE UK ETD SPECIMEN ADULT"


def test_without_a_surname_the_full_name_is_used() -> None:
    (page,) = read(_one_file(given_names="ANGELA", full_name="ANGELA ZOE"), PHOTO)

    assert page.printed.full_name == "ANGELA ZOE"


def test_the_prompt_asks_for_surname_and_given_names() -> None:
    assert '"surname"' in PROMPT and '"given_names"' in PROMPT


@pytest.mark.parametrize(
    ("number", "code", "expected"),
    [
        (" D ", "DEU", None),
        ("d e u", "DEU", None),
        (" A 1 2 3 ", None, None),
        ("ABC DE", "abcde", None),
        (" A 1234 ", "DEU", "A 1234"),
    ],
)
def test_only_plausible_passport_numbers_are_read(number, code, expected) -> None:
    (page,) = read(_one_file(passport_number=number, nationality_code=code), PHOTO)

    assert page.printed.passport_number == expected


def test_visibility_discards_values_even_when_the_model_supplies_them() -> None:
    nova = _one_file(
        full_name="Synthetic Sample",
        passport_number="ZZ0000046",
        nationality="New Zealand",
        date_of_birth="1990-01-01",
        expiry_date="2032-01-01",
        mrz_line_1="A" * 44,
        mrz_line_2="B" * 44,
        confidence={"passport_number": "high"},
        visibility={
            "full_name": "unreadable",
            "passport_number": "covered",
            "date_of_birth": "covered",
            "expiry_date": "unreadable",
            "mrz": "covered",
        },
    )

    (reading,) = read(nova, PHOTO)

    assert reading.printed.nationality == "New Zealand"
    assert reading.printed.full_name is None
    assert reading.printed.passport_number is None
    assert reading.printed.date_of_birth is None
    assert reading.printed.expiry_date is None
    assert reading.mrz is None
    assert reading.confidence == {}
    assert reading.visibility["passport_number"] == "covered"
