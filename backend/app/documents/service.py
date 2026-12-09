"""Receive an upload: gate it, save the files to S3 with labels, then record the row.

S3 comes first. Once the files are there the customer's part is done, so a database
problem never sends them back: the row gets a quick retry, and if it still fails the
labelled files are kept and the failure is logged (without customer data).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError

from app.chat.document_request import DocumentKind
from app.documents.repository import DocumentRepository, DocumentUpload, StoredFile
from app.documents.upload_gate import (
    EXTENSIONS,
    AcceptedFile,
    IncomingFile,
    Rejection,
    check_upload,
)
from app.integrations.storage import upload_file_key, upload_folder
from app.observability.metrics import emit_safely

logger = logging.getLogger(__name__)
RECORD_ATTEMPTS = 2


class FileStore(Protocol):
    def upload(
        self, key: str, data: bytes, content_type: str, metadata: Mapping[str, str]
    ) -> None: ...
    def delete(self, key: str) -> None: ...


@dataclass(frozen=True)
class Received:
    document: DocumentKind
    file_count: int
    # One photo or scan (not a PDF) may be only one side of a two-sided document.
    is_single_image: bool = False
    upload_id: UUID | None = None
    # What was saved, kept for the passport check (no second trip to S3).
    files: tuple[AcceptedFile, ...] = ()
    keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class Rejected:
    rejection: Rejection


@dataclass(frozen=True)
class NotSaved:
    """Our side failed (S3 or the database): never "received", the customer can retry."""


UploadOutcome = Received | Rejected | NotSaved


class DocumentIntake:
    def __init__(
        self,
        storage: FileStore,
        repository: DocumentRepository,
        new_id: Callable[[], UUID] = uuid4,
    ) -> None:
        self._storage = storage
        self._repository = repository
        self._new_id = new_id

    def receive(
        self,
        ref: str | None,
        document: DocumentKind,
        files: Sequence[IncomingFile],
        uploader_name: str | None = None,
    ) -> UploadOutcome:
        """ref None: a passport check without an application, under the given name."""
        outcome = self._receive(ref, document, files, uploader_name)
        if isinstance(outcome, Received):
            label = "received"
        elif isinstance(outcome, Rejected):
            label = "rejected"
        else:
            label = "not_saved"
        emit_safely({"DocumentUploads": (1, "Count")}, {"Outcome": label})
        return outcome

    def _receive(
        self,
        ref: str | None,
        document: DocumentKind,
        files: Sequence[IncomingFile],
        uploader_name: str | None,
    ) -> UploadOutcome:
        checked = check_upload(files)
        if isinstance(checked, Rejection):
            logger.info("document upload rejected reason=%s", checked.reason)
            return Rejected(checked)
        upload_id = self._new_id()
        labels = {
            "application-ref": ref or "none",
            "document": document,
            "upload-id": upload_id.hex,
        }
        stored: list[StoredFile] = []
        try:
            for index, file in enumerate(checked, start=1):
                stored.append(self._store(upload_id, index, file, labels))
        except (BotoCoreError, ClientError) as exc:
            logger.warning("document upload not saved reason=%s", type(exc).__name__)
            self._remove(stored)  # no half-saved upload: the customer sends it again
            return NotSaved()
        upload = DocumentUpload(
            upload_id,
            ref,
            document,
            upload_folder(upload_id),
            tuple(stored),
            uploader_name=uploader_name,
        )
        if not self._record(upload):
            # Staff can't see it without a row, so don't promise a check. The labelled
            # files stay (and expire after 30 days); the customer retries.
            return NotSaved()
        logger.info("document upload received files=%d", len(stored))
        is_single_image = len(stored) == 1 and stored[0].kind != "pdf"
        return Received(
            document,
            len(stored),
            is_single_image,
            upload_id,
            tuple(checked),
            tuple(file.key for file in stored),
        )

    def link_ticket(self, ids: Sequence[UUID], ticket_id: str) -> None:
        """Point the upload's rows at the ticket it caused, for the staff list."""
        try:
            self._repository.link_ticket(ids, ticket_id)
        except Exception as exc:  # noqa: BLE001 - the ticket stands; only the link is lost
            logger.warning("document ticket link failed reason=%s", type(exc).__name__)

    def _store(
        self,
        upload_id: UUID,
        index: int,
        file: AcceptedFile,
        labels: Mapping[str, str],
    ) -> StoredFile:
        key = upload_file_key(upload_id, index, EXTENSIONS[file.kind])
        self._storage.upload(key, file.data, file.content_type, labels)
        return StoredFile(key, file.kind, file.pages)

    def _remove(self, stored: list[StoredFile]) -> None:
        for file in stored:
            try:
                self._storage.delete(file.key)
            except (BotoCoreError, ClientError) as exc:
                # Labelled and expiring in 30 days, so a leftover is never an orphan.
                logger.warning(
                    "partial upload not removed reason=%s", type(exc).__name__
                )

    def _record(self, upload: DocumentUpload) -> bool:
        reason = ""
        for _ in range(RECORD_ATTEMPTS):
            try:
                self._repository.add(upload)
                return True
            except Exception as exc:  # noqa: BLE001 - files are safe in S3 either way
                reason = type(exc).__name__
        logger.error(
            "document record failed attempts=%d reason=%s",
            RECORD_ATTEMPTS,
            reason,
        )
        return False
