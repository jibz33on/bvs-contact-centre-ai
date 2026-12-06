"""The Nova reader: one labelled call, a reading per file, and any failure is ReadFailed."""

import json
from datetime import date
from io import BytesIO

import pytest
from botocore.exceptions import ReadTimeoutError
from PIL import Image

from app.documents.passport_reader import (
    MAX_IMAGE_SIDE,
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
