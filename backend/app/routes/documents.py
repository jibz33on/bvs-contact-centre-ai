"""POST /api/documents: the files a customer sends from the chat's upload button.

Only HTTP lives here: read the form, hand the files to the chat (which checks the
upload offer) and return the chat reply. The rules are in app.documents.
"""

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from app.chat.schemas import ChatResponse
from app.chat.service import ChatService
from app.config import get_settings
from app.documents.passport_check import PassportChecker
from app.documents.passport_reader import nova_passport_reader
from app.documents.repository import PostgresDocumentRepository
from app.documents.service import DocumentIntake
from app.documents.upload_gate import MAX_FILE_BYTES, MAX_FILES, IncomingFile
from app.integrations.storage import StorageConfigError, get_document_storage
from app.routes.chat import enforce_rate_limit, get_chat_service

router = APIRouter(tags=["documents"])
# A little room above 4 full files for the form's own boundaries and fields.
MAX_REQUEST_BYTES = MAX_FILES * MAX_FILE_BYTES + 1024 * 1024
NO_OFFER = {
    "code": "no_upload_offer",
    "message": "Please ask in the chat first, and I'll show you where to upload.",
}


@lru_cache
def _intake() -> DocumentIntake:
    return DocumentIntake(get_document_storage(), PostgresDocumentRepository())


def get_document_intake() -> DocumentIntake:
    """503, not a crash, when the document bucket isn't configured (e.g. locally)."""
    try:
        return _intake()
    except StorageConfigError:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "uploads_unavailable",
                "message": "Uploads aren't available right now. Please try later.",
            },
        ) from None


@lru_cache
def _checker(chat: ChatService) -> PassportChecker | None:
    settings = get_settings()
    if not settings.document_check_enabled:
        return None
    reader = nova_passport_reader(
        settings.aws_region,
        settings.document_check_model,
        settings.document_check_timeout_seconds,
    )
    return PassportChecker(
        reader,
        get_document_storage(),
        PostgresDocumentRepository(),
        chat.applications,
        settings.document_check_model,
    )


def get_passport_checker(
    chat: Annotated[ChatService, Depends(get_chat_service)],
) -> PassportChecker | None:
    """None (uploads are just "received") when checking is off or can't be set up."""
    try:
        return _checker(chat)
    except StorageConfigError:
        return None


def limit_request_size(request: Request) -> None:
    """Refuse an oversized body from its header, before the form is parsed."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_REQUEST_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "too_large",
                "message": "Please send up to 4 files of 10 MB.",
            },
        )


@router.post(
    "/documents",
    dependencies=[Depends(limit_request_size), Depends(enforce_rate_limit)],
)
def upload_documents(
    session_id: Annotated[UUID, Form(alias="sessionId")],
    files: Annotated[list[UploadFile], File()],
    chat: Annotated[ChatService, Depends(get_chat_service)],
    intake: Annotated[DocumentIntake, Depends(get_document_intake)],
    checker: Annotated[PassportChecker | None, Depends(get_passport_checker)],
) -> ChatResponse:
    """Sync on purpose, like /chat: S3, Nova and the database are blocking calls."""
    response = chat.handle_upload(str(session_id), _read(files), intake, checker)
    if response is None:
        raise HTTPException(status_code=409, detail=NO_OFFER)
    return response


def _read(files: list[UploadFile]) -> list[IncomingFile]:
    """Read at most 10 MB + 1 byte per file: enough for the gate to see "too large".
    With too many files nothing is read; the gate only needs the count."""
    if len(files) > MAX_FILES:
        return [IncomingFile(file.filename or "file", b"") for file in files]
    return [
        IncomingFile(file.filename or "file", file.file.read(MAX_FILE_BYTES + 1))
        for file in files
    ]
