"""Where an upload is recorded: one row per upload in the documents table.

The row links the files in S3 to the application. After the passport check, the row
holds what was read and the result (extracted_fields) and its check_status.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy import Engine, text

from app.chat.document_request import DocumentKind
from app.documents.upload_gate import FileKind
from app.integrations.db import get_engine

# received: saved, not checked automatically · incomplete: waiting for the back page ·
# good · problem: staff review · expired: needs a renewed passport · unreadable.
UploadStatus = Literal[
    "received", "incomplete", "good", "problem", "expired", "unreadable"
]


@dataclass(frozen=True)
class StoredFile:
    key: str
    kind: FileKind
    pages: int


@dataclass(frozen=True)
class DocumentUpload:
    id: UUID
    application_ref: str | None
    document: DocumentKind
    folder: str
    files: tuple[StoredFile, ...]
    status: UploadStatus = "received"
    # A passport check without an application: the name they gave (shown to staff).
    uploader_name: str | None = None


class DocumentRepository(Protocol):
    def add(self, upload: DocumentUpload) -> None: ...
    def record_check(
        self, ids: Sequence[UUID], status: UploadStatus, result: Mapping[str, object]
    ) -> None: ...
    def link_ticket(self, ids: Sequence[UUID], ticket_id: str) -> None: ...


class InMemoryDocumentRepository:
    """For tests and the offline demo."""

    def __init__(self) -> None:
        self.uploads: tuple[DocumentUpload, ...] = ()
        self.results: dict[UUID, Mapping[str, object]] = {}
        self.tickets: dict[UUID, str] = {}

    def add(self, upload: DocumentUpload) -> None:
        self.uploads = (*self.uploads, upload)

    def record_check(
        self, ids: Sequence[UUID], status: UploadStatus, result: Mapping[str, object]
    ) -> None:
        self.uploads = tuple(
            replace(upload, status=status) if upload.id in ids else upload
            for upload in self.uploads
        )
        self.results = {**self.results, **{upload_id: result for upload_id in ids}}

    def link_ticket(self, ids: Sequence[UUID], ticket_id: str) -> None:
        self.tickets = {**self.tickets, **{upload_id: ticket_id for upload_id in ids}}


INSERT = text(
    """
    INSERT INTO documents
        (id, application_ref, type, s3_key, files, check_status, extracted_fields)
    VALUES (:id, :application_ref, :type, :s3_key, CAST(:files AS jsonb), :status,
            CAST(:extracted AS jsonb))
    """
)


RECORD_CHECK = text(
    """
    UPDATE documents
    SET check_status = :status, extracted_fields = CAST(:result AS jsonb)
    WHERE id = ANY(:ids)
    """
)


LINK_TICKET = text("UPDATE documents SET ticket_id = :ticket_id WHERE id = ANY(:ids)")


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
                    "extracted": json.dumps(_initial(upload)),
                },
            )

    def record_check(
        self, ids: Sequence[UUID], status: UploadStatus, result: Mapping[str, object]
    ) -> None:
        with self._engine().begin() as connection:
            connection.execute(
                RECORD_CHECK,
                {"ids": list(ids), "status": status, "result": json.dumps(result)},
            )

    def link_ticket(self, ids: Sequence[UUID], ticket_id: str) -> None:
        with self._engine().begin() as connection:
            connection.execute(
                LINK_TICKET, {"ids": list(ids), "ticket_id": UUID(ticket_id)}
            )


def _initial(upload: DocumentUpload) -> dict[str, object]:
    """Before any check: who sent it when there's no application to say so."""
    return {"uploader_name": upload.uploader_name} if upload.uploader_name else {}
