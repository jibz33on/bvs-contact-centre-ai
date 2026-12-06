"""Round 1: only small, real PDF, PNG or JPEG files get through, before anything is saved."""

import pytest

from app.documents.upload_gate import (
    MAX_FILE_BYTES,
    IncomingFile,
    Rejection,
    check_upload,
)
from tests import document_files as files

pytestmark = pytest.mark.unit


def incoming(data: bytes, name: str = "passport.jpg") -> IncomingFile:
    return IncomingFile(name, data)


def test_accepts_one_photo() -> None:
    (accepted,) = check_upload([incoming(files.jpeg())])

    assert (accepted.kind, accepted.content_type, accepted.pages) == (
        "jpeg",
        "image/jpeg",
        1,
    )


def test_accepts_a_mix_of_pdf_and_photos_up_to_four_pages() -> None:
    accepted = check_upload(
        [
            incoming(files.pdf(pages=2), "passport.pdf"),
            incoming(files.png(), "front.png"),
            incoming(files.jpeg(), "back.jpg"),
        ]
    )

    assert [f.kind for f in accepted] == ["pdf", "png", "jpeg"]
    assert sum(f.pages for f in accepted) == 4


def test_type_comes_from_the_bytes_not_the_name() -> None:
    (accepted,) = check_upload([incoming(files.png(), "passport.pdf")])

    assert accepted.kind == "png"


@pytest.mark.parametrize(
    ("upload", "reason"),
    [
        ([], "no_files"),
        ([incoming(files.jpeg())] * 5, "too_many_files"),
        ([incoming(b"")], "empty"),
        ([incoming(files.WORD, "passport.jpg")], "wrong_type"),
        ([incoming(b"hello, this is text", "passport.pdf")], "wrong_type"),
        ([incoming(files.pdf(pages=5), "scan.pdf")], "too_many_pages"),
        (
            [
                incoming(files.pdf(pages=3), "a.pdf"),
                incoming(files.pdf(pages=2), "b.pdf"),
            ],
            "too_many_pages",
        ),
        ([incoming(files.pdf(password="secret"), "locked.pdf")], "unreadable"),
        ([incoming(b"%PDF-1.4 broken", "broken.pdf")], "unreadable"),
        ([incoming(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, "broken.png")], "unreadable"),
        ([incoming(b"\xff\xd8\xff" + b"\x00" * 20, "broken.jpg")], "unreadable"),
    ],
)
def test_rejects_with_a_reason(upload: list[IncomingFile], reason: str) -> None:
    result = check_upload(upload)

    assert isinstance(result, Rejection)
    assert result.reason == reason


def test_rejects_a_file_over_ten_megabytes() -> None:
    big = files.jpeg() + b"\x00" * MAX_FILE_BYTES

    result = check_upload([incoming(big, "huge.jpg")])

    assert isinstance(result, Rejection)
    assert result.reason == "too_large"
    assert result.file_name == "huge.jpg"


def test_names_the_file_that_failed() -> None:
    result = check_upload(
        [incoming(files.jpeg(), "front.jpg"), incoming(files.WORD, "notes.docx")]
    )

    assert isinstance(result, Rejection)
    assert (result.reason, result.file_name) == ("wrong_type", "notes.docx")
