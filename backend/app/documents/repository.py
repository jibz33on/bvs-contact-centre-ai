"""Where an upload is recorded: one row per upload in the documents table.

The row links the files in S3 to the application. Pieces 2 and 3 add what was read
and the check result; piece 1 only records that the files were received.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy import Engine, text

from app.chat.document_request import DocumentKind
from app.documents.upload_gate import FileKind
from app.integrations.db import get_engine

UploadStatus = Literal["received"]


@dataclass(frozen=True)
class StoredFile:
    key: str
    kind: FileKind
    pages: int


@dataclass(frozen=True)
class DocumentUpload:
    id: UUID
    application_ref: str
    document: DocumentKind
    folder: str
    files: tuple[StoredFile, ...]
    status: UploadStatus = "received"


class DocumentRepository(Protocol):
    def add(self, upload: DocumentUpload) -> None: ...


class InMemoryDocumentRepository:
    """For tests and the offline demo."""

    def __init__(self) -> None:
        self.uploads: tuple[DocumentUpload, ...] = ()

    def add(self, upload: DocumentUpload) -> None:
        self.uploads = (*self.uploads, upload)


INSERT = text(
    """
    INSERT INTO documents (id, application_ref, type, s3_key, files, check_status)
    VALUES (:id, :application_ref, :type, :s3_key, CAST(:files AS jsonb), :status)
    """
)


class PostgresDocumentRepository:
    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine

    def add(self, upload: DocumentUpload) -> None:
        with self._engine().begin() as connection:
            connection.execute(
                INSERT,
                {
                    "id": upload.id,
                    "application_ref": upload.application_ref,
                    "type": upload.document,
                    "s3_key": upload.folder,
                    "files": json.dumps([asdict(file) for file in upload.files]),
                    "status": upload.status,
                },
            )
