"""Piece 1: a checked upload is saved to S3 with labels, then recorded in the database."""

from typing import Any
from uuid import UUID

import pytest
from botocore.exceptions import ClientError

from app.documents.repository import InMemoryDocumentRepository
from app.documents.service import DocumentIntake, NotSaved, Received, Rejected
from app.documents.upload_gate import IncomingFile
from tests import document_files as files

pytestmark = pytest.mark.unit
UPLOAD_ID = UUID(int=7)


class FakeStorage:
    def __init__(self, fail_on: int | None = None) -> None:
        self.saved: list[dict[str, Any]] = []
        self._fail_on = fail_on

    def upload(
        self, key: str, data: bytes, content_type: str, metadata: dict[str, str]
    ) -> None:
        if self._fail_on == len(self.saved) + 1:
            raise ClientError({"Error": {"Code": "500"}}, "PutObject")
        self.saved.append(
            {"key": key, "type": content_type, "metadata": metadata, "size": len(data)}
        )

    def delete(self, key: str) -> None:
        self.saved = [item for item in self.saved if item["key"] != key]


class FlakyRepository(InMemoryDocumentRepository):
    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures

    def add(self, upload: Any) -> None:
        if self.failures:
            self.failures -= 1
            raise RuntimeError("database down")
        super().add(upload)


def intake(
    storage: FakeStorage, repository: InMemoryDocumentRepository
) -> DocumentIntake:
    return DocumentIntake(storage, repository, new_id=lambda: UPLOAD_ID)


def two_photos() -> list[IncomingFile]:
    return [
        IncomingFile("front.jpg", files.jpeg()),
        IncomingFile("back.png", files.png()),
    ]


def test_saves_each_file_with_labels_then_records_one_row() -> None:
    storage, repository = FakeStorage(), InMemoryDocumentRepository()

    outcome = intake(storage, repository).receive("BVS-10102", "passport", two_photos())

    prefix = f"documents/{UPLOAD_ID.hex}/"
    assert isinstance(outcome, Received)
    assert (outcome.document, outcome.file_count) == ("passport", 2)
    assert outcome.upload_id == UPLOAD_ID
    assert outcome.keys == (f"{prefix}1.jpg", f"{prefix}2.png")
    assert [file.kind for file in outcome.files] == ["jpeg", "png"]
    assert [s["key"] for s in storage.saved] == [f"{prefix}1.jpg", f"{prefix}2.png"]
    assert [s["type"] for s in storage.saved] == ["image/jpeg", "image/png"]
    assert storage.saved[0]["metadata"] == {
        "application-ref": "BVS-10102",
        "document": "passport",
        "upload-id": UPLOAD_ID.hex,
    }
    (row,) = repository.uploads
    assert (row.id, row.application_ref, row.document, row.status) == (
        UPLOAD_ID,
        "BVS-10102",
        "passport",
        "received",
    )
    assert row.folder == prefix
    assert [(f.key, f.kind, f.pages) for f in row.files] == [
        (f"{prefix}1.jpg", "jpeg", 1),
        (f"{prefix}2.png", "png", 1),
    ]


def test_customer_file_names_never_reach_storage() -> None:
    storage = FakeStorage()

    intake(storage, InMemoryDocumentRepository()).receive(
        "BVS-10102", "passport", [IncomingFile("Aisha Khan passport.jpg", files.jpeg())]
    )

    assert "Aisha" not in str(storage.saved)


def test_a_rejected_upload_saves_nothing() -> None:
    storage, repository = FakeStorage(), InMemoryDocumentRepository()

    outcome = intake(storage, repository).receive(
        "BVS-10102", "passport", [IncomingFile("notes.docx", files.WORD)]
    )

    assert isinstance(outcome, Rejected)
    assert outcome.rejection.reason == "wrong_type"
    assert not storage.saved and not repository.uploads


def test_an_s3_failure_records_nothing_and_leaves_no_partial_batch() -> None:
    storage, repository = FakeStorage(fail_on=2), InMemoryDocumentRepository()

    outcome = intake(storage, repository).receive("BVS-10102", "passport", two_photos())

    assert outcome == NotSaved()
    assert not repository.uploads
    assert not storage.saved  # the first file of this attempt was removed


def test_a_database_blip_is_retried() -> None:
    repository = FlakyRepository(failures=1)

    outcome = intake(FakeStorage(), repository).receive(
        "BVS-10102", "passport", two_photos()
    )

    assert isinstance(outcome, Received)
    assert len(repository.uploads) == 1


def test_a_database_outage_keeps_the_labelled_files_but_never_says_received() -> None:
    storage, repository = FakeStorage(), FlakyRepository(failures=5)

    outcome = intake(storage, repository).receive("BVS-10102", "passport", two_photos())

    assert outcome == NotSaved()  # staff couldn't find it, so don't promise a check
    assert (
        len(storage.saved) == 2
    )  # never deleted: labelled, and they expire in 30 days
    assert not repository.uploads
