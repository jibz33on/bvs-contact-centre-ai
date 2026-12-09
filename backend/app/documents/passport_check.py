"""Check an uploaded passport: Nova reads, the rules decide, the row and case update.

Runs straight after the upload is saved. Anything going wrong on our side (Nova slow
or down, S3 or the database failing) gives "not checked": the files are safe and staff
check them by hand. Logs the outcome only, never what was read.
"""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from typing import Protocol
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError

from app.cases.application import Application
from app.cases.applications import ApplicationRepository
from app.cases.demo_calendar import today as demo_today
from app.chat.document_request import blocker_document
from app.documents.passport_reader import ReadableFile, ReadFailed
from app.documents.passport_rules import (
    NOT_CHECKED,
    PageReading,
    Verdict,
    decide,
    field_evidence,
    field_visibility,
)
from app.documents.repository import DocumentRepository, UploadStatus
from app.documents.service import Received
from app.documents.upload_gate import FileKind
from app.observability.metrics import emit_safely

logger = logging.getLogger(__name__)

STATUS: dict[str, UploadStatus] = {
    "good": "good",
    "needs_back_page": "incomplete",
    "unreadable": "unreadable",
    "wrong_document": "unreadable",
    "expiring": "expired",
    "problem": "problem",
}
_KIND_BY_EXTENSION: dict[str, FileKind] = {"pdf": "pdf", "png": "png", "jpg": "jpeg"}


class PassportReader(Protocol):
    def read(self, files: Sequence[ReadableFile]) -> tuple[PageReading, ...]: ...


class FileSource(Protocol):
    def download(self, key: str) -> bytes: ...


class PassportChecker:
    def __init__(
        self,
        reader: PassportReader,
        files: FileSource,
        documents: DocumentRepository,
        applications: ApplicationRepository,
        model_id: str,
        today: Callable[[], date] = demo_today,
    ) -> None:
        self._reader = reader
        self._files = files
        self._documents = documents
        self._applications = applications
        self._model_id = model_id
        self._today = today

    def check(
        self,
        application: Application,
        received: Received,
        front: tuple[str, tuple[str, ...]] | None = None,
        can_ask_back_page: bool = False,
    ) -> Verdict:
        """`front` is (upload id, S3 keys) of the page this back page belongs to."""
        return self._counted(
            application.name, application, received, front, can_ask_back_page
        )

    def check_walk_in(
        self,
        name: str,
        received: Received,
        front: tuple[str, tuple[str, ...]] | None = None,
        can_ask_back_page: bool = False,
    ) -> Verdict:
        """A passport without an application: checked against the name given; no case
        changes."""
        return self._counted(name, None, received, front, can_ask_back_page)

    def _counted(
        self,
        owner: str,
        application: Application | None,
        received: Received,
        front: tuple[str, tuple[str, ...]] | None,
        can_ask_back_page: bool,
    ) -> Verdict:
        verdict = self._check(owner, application, received, front, can_ask_back_page)
        emit_safely({"PassportChecks": (1, "Count")}, {"Outcome": verdict.outcome})
        return verdict

    def _check(
        self,
        owner: str,
        application: Application | None,
        received: Received,
        front: tuple[str, tuple[str, ...]] | None,
        can_ask_back_page: bool,
    ) -> Verdict:
        try:
            earlier = [self._earlier_file(key) for key in front[1]] if front else []
            new = [ReadableFile(file.kind, file.data) for file in received.files]
            pages = self._reader.read([*earlier, *new])
        except (ReadFailed, BotoCoreError, ClientError) as exc:
            logger.warning("passport not checked reason=%s", type(exc).__name__)
            return NOT_CHECKED
        today = self._today()
        verdict = decide(pages, owner, today, can_ask_back_page)
        ids = [i for i in (received.upload_id, _uuid(front)) if i is not None]
        visibility = field_visibility(pages)
        if verdict.unreadable_fields:
            for name in verdict.printed.missing():
                if name.replace("_", " ") in verdict.unreadable_fields:
                    visibility.setdefault(name, "unreadable")
        evidence = {
            **field_evidence(list(pages), verdict.printed, today),
            "visibility": visibility,
            "corrected": dict(verdict.corrected),
        }
        uploader = owner if application is None else None
        if not self._record(ids, verdict, evidence, uploader):
            return NOT_CHECKED
        if verdict.outcome == "good" and application is not None:
            self._unblock(application)
        logger.info(
            "passport checked outcome=%s problem=%s mrz_checked=%s",
            verdict.outcome,
            verdict.problem,
            verdict.mrz_checked,
        )
        return verdict

    def _earlier_file(self, key: str) -> ReadableFile:
        extension = key.rsplit(".", 1)[-1]
        return ReadableFile(_KIND_BY_EXTENSION[extension], self._files.download(key))

    def _record(
        self,
        ids: list[UUID],
        verdict: Verdict,
        evidence: dict[str, object],
        uploader: str | None,
    ) -> bool:
        result = self._result(verdict, ids, evidence, uploader)
        try:
            self._documents.record_check(ids, STATUS[verdict.outcome], result)
        except Exception as exc:  # noqa: BLE001 - files are safe; staff check by hand
            logger.error("passport result not saved reason=%s", type(exc).__name__)
            return False
        return True

    def _unblock(self, application: Application) -> None:
        """Good passport: the case stops waiting for it. Staff can still see the row."""
        if blocker_document(application.blocker) != "passport":
            return
        try:
            self._applications.clear_blocker(application.ref)
        except Exception as exc:  # noqa: BLE001 - the result is saved; staff can update
            logger.error("case not updated after check reason=%s", type(exc).__name__)

    def _result(
        self,
        verdict: Verdict,
        ids: Sequence[UUID],
        evidence: dict[str, object],
        uploader: str | None,
    ) -> dict[str, object]:
        printed = verdict.printed
        result: dict[str, object] = {
            "version": 1,
            # Pages checked together share one id, so staff counts see one check.
            "check_id": str(ids[-1]),
            "outcome": verdict.outcome,
            "problem": verdict.problem,
            "notes": list(verdict.notes),
            "mrz_checked": verdict.mrz_checked,
            "fields": {
                "full_name": printed.full_name,
                "passport_number": printed.passport_number,
                "nationality": printed.nationality,
                "nationality_code": printed.nationality_code,
                "date_of_birth": _iso(printed.date_of_birth),
                "expiry_date": _iso(printed.expiry_date),
            },
            "evidence": evidence,
            "model": self._model_id,
            "checked_at": datetime.now(UTC).isoformat(),
        }
        if uploader:
            result["uploader_name"] = uploader
        return result


def _uuid(front: tuple[str, tuple[str, ...]] | None) -> UUID | None:
    return UUID(front[0]) if front else None


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None
