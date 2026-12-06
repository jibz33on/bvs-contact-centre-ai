"""Unit tests for S3 document storage. No AWS calls."""

import io
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError

from app.integrations.storage import (
    DOCUMENT_PREFIX,
    DocumentStorage,
    StorageConfigError,
    new_document_key,
)

BUCKET = "test-bucket"


@pytest.fixture
def s3_client() -> MagicMock:
    return MagicMock()


@pytest.mark.unit
def test_new_document_key_is_random_and_keeps_only_the_extension() -> None:
    first = new_document_key("Passport Scan.PDF")
    second = new_document_key("Passport Scan.PDF")

    assert first.startswith(DOCUMENT_PREFIX)
    assert first.endswith(".pdf")
    assert "Passport" not in first
    assert first != second


@pytest.mark.unit
@pytest.mark.parametrize(
    "filename", ["no-extension", "evil.p/../x", "weird.ext$", "a.toolongextension"]
)
def test_new_document_key_drops_unsafe_or_missing_extensions(filename: str) -> None:
    key = new_document_key(filename)

    assert key.startswith(DOCUMENT_PREFIX)
    assert "." not in key.removeprefix(DOCUMENT_PREFIX)


@pytest.mark.unit
def test_storage_requires_a_bucket(s3_client: MagicMock) -> None:
    with pytest.raises(StorageConfigError):
        DocumentStorage(s3_client, "")


@pytest.mark.unit
def test_upload_puts_object_in_configured_bucket(s3_client: MagicMock) -> None:
    storage = DocumentStorage(s3_client, BUCKET)

    storage.upload("documents/abc.pdf", b"data", "application/pdf")

    s3_client.put_object.assert_called_once_with(
        Bucket=BUCKET,
        Key="documents/abc.pdf",
        Body=b"data",
        ContentType="application/pdf",
        Metadata={},
    )


@pytest.mark.unit
def test_download_returns_object_bytes(s3_client: MagicMock) -> None:
    s3_client.get_object.return_value = {"Body": io.BytesIO(b"data")}
    storage = DocumentStorage(s3_client, BUCKET)

    assert storage.download("documents/abc.pdf") == b"data"
    s3_client.get_object.assert_called_once_with(Bucket=BUCKET, Key="documents/abc.pdf")


@pytest.mark.unit
def test_delete_removes_object(s3_client: MagicMock) -> None:
    storage = DocumentStorage(s3_client, BUCKET)

    storage.delete("documents/abc.pdf")

    s3_client.delete_object.assert_called_once_with(
        Bucket=BUCKET, Key="documents/abc.pdf"
    )


@pytest.mark.unit
def test_is_reachable_true_when_head_bucket_succeeds(s3_client: MagicMock) -> None:
    storage = DocumentStorage(s3_client, BUCKET)

    assert storage.is_reachable() is True
    s3_client.head_bucket.assert_called_once_with(Bucket=BUCKET)


@pytest.mark.unit
def test_is_reachable_false_when_access_is_denied(s3_client: MagicMock) -> None:
    s3_client.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadBucket"
    )
    storage = DocumentStorage(s3_client, BUCKET)

    assert storage.is_reachable() is False


def test_upload_attaches_labels_as_s3_metadata(s3_client: MagicMock) -> None:
    storage = DocumentStorage(s3_client, "test-bucket")

    storage.upload("documents/a/1.jpg", b"data", "image/jpeg", {"document": "passport"})

    s3_client.put_object.assert_called_once_with(
        Bucket="test-bucket",
        Key="documents/a/1.jpg",
        Body=b"data",
        ContentType="image/jpeg",
        Metadata={"document": "passport"},
    )


def test_upload_file_key_groups_an_upload_in_one_folder() -> None:
    from uuid import UUID

    from app.integrations.storage import upload_file_key

    assert upload_file_key(UUID(int=1), 2, ".pdf") == (
        f"documents/{UUID(int=1).hex}/2.pdf"
    )
