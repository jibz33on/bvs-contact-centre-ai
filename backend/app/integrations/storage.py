"""Amazon S3 document storage.

The only place the app talks to S3. Documents are stored privately under random keys;
the bucket itself enforces encryption, HTTPS-only access and 30-day expiry.
"""

import logging
import uuid
from collections.abc import Mapping
from functools import lru_cache
from pathlib import PurePath
from typing import Any, Protocol

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.config import get_settings

logger = logging.getLogger(__name__)

DOCUMENT_PREFIX = "documents/"
MAX_SUFFIX_LENGTH = 10


class StorageConfigError(RuntimeError):
    """The storage settings are missing or incomplete."""


class S3Client(Protocol):
    def put_object(self, **kwargs: Any) -> dict[str, Any]: ...
    def get_object(self, **kwargs: Any) -> dict[str, Any]: ...
    def delete_object(self, **kwargs: Any) -> dict[str, Any]: ...
    def head_bucket(self, **kwargs: Any) -> dict[str, Any]: ...


def new_document_key(filename: str) -> str:
    """Random object key that keeps only the file extension, never the customer's filename."""
    suffix = PurePath(filename).suffix.lower()
    is_safe_suffix = suffix[1:].isalnum() and len(suffix) <= MAX_SUFFIX_LENGTH
    return f"{DOCUMENT_PREFIX}{uuid.uuid4().hex}{suffix if is_safe_suffix else ''}"


def upload_folder(upload_id: uuid.UUID) -> str:
    """documents/<upload id>/: one folder per upload."""
    return f"{DOCUMENT_PREFIX}{upload_id.hex}/"


def upload_file_key(upload_id: uuid.UUID, index: int, extension: str) -> str:
    """documents/<upload id>/<n>.<ext>: numbered files, never the customer's file name."""
    return f"{upload_folder(upload_id)}{index}{extension}"


class DocumentStorage:
    def __init__(self, client: S3Client, bucket: str) -> None:
        if not bucket:
            raise StorageConfigError("S3_DOCUMENT_BUCKET must be set")
        self._client = client
        self._bucket = bucket

    def upload(
        self,
        key: str,
        data: bytes,
        content_type: str,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        """Metadata labels the file (application, document, upload) so it is never an
        orphan, even if the database row can't be written."""
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            Metadata=dict(metadata or {}),
        )

    def download(self, key: str) -> bytes:
        response = self._client.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=key)

    def is_reachable(self) -> bool:
        """HeadBucket: the bucket exists and the app is allowed to use it."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except (BotoCoreError, ClientError) as exc:
            logger.warning("Storage readiness check failed: %s", type(exc).__name__)
            return False
        return True


@lru_cache
def get_document_storage() -> DocumentStorage:
    """The app-wide storage, created on first use so startup never depends on AWS."""
    settings = get_settings()
    client = boto3.client("s3", region_name=settings.aws_region)
    return DocumentStorage(client, settings.s3_document_bucket)
