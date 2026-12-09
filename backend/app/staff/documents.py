"""The staff Documents list: every upload with what the check found.

Demo only: there is no staff login, and only sample passports are uploaded, so staff
see every field the AI read in full, next to the image itself, to judge the reading.
Images are linked by position; storage keys never leave the server.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import Engine, text

from app.chat.triage import DOCUMENT_TRIAGE
from app.integrations.db import get_engine

# Needing a person first, so an old upload awaiting review is never cut off.
MAX_ROWS = 200
IMAGE_URL = "/api/staff/documents/{id}/files/{index}"

DOCUMENT_LABELS = {
    "passport": "Passport",
    "visa-copy": "Visa copy",
    "emirates-id": "Emirates ID",
}
# Status → (label, does a person need to look at it?)
STATUS_LABELS: Mapping[str, tuple[str, bool]] = {
    "good": ("Good", False),
    "problem": ("Needs a person", True),
    "expired": ("Expired or expiring", True),
    "unreadable": ("Unreadable", True),
    "received": ("Not checked", True),
    "incomplete": ("Waiting for the back page", False),
}
NEXT_STEPS = {
    "good": "Nothing to do: the passport passed every check.",
    "unreadable": "The customer was asked for a clearer photo.",
    "received": "Check the document by hand.",
    "incomplete": "Wait for the back page; the customer has the upload button.",
}


@dataclass(frozen=True)
class DocumentRow:
    id: str
    document: str
    status: str
    received_at: datetime
    files: int
    application_ref: str | None = None
    customer: str | None = field(default=None, repr=False)
    ticket_number: str | None = None
    result: Mapping[str, Any] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class StoredImage:
    key: str
    kind: str


def next_step(status: str, problem: str | None) -> str:
    """The AI's suggestion; the staff member decides and acts on the ticket."""
    if status == "problem" and problem in DOCUMENT_TRIAGE:
        return DOCUMENT_TRIAGE[problem].next_action
    if status == "expired":
        return DOCUMENT_TRIAGE["expiring"].next_action
    return NEXT_STEPS.get(status, "Check the document by hand.")


def _read(result: Mapping[str, Any]) -> dict[str, str | None] | None:
    fields = result.get("fields")
    if not isinstance(fields, Mapping):
        return None
    return {
        "fullName": fields.get("full_name"),
        "passportNumber": fields.get("passport_number"),
        "nationality": fields.get("nationality"),
        "dateOfBirth": fields.get("date_of_birth"),
        "expiryDate": fields.get("expiry_date"),
    }


def _evidence(result: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """How far to trust each field: checked against the MRZ, and the AI's own guess.
    None for checks made before evidence was recorded."""
    evidence = result.get("evidence")
    return evidence if isinstance(evidence, Mapping) else None


def _reason(notes: Any, label: str) -> str:
    if not isinstance(notes, list) or not notes:
        return label
    prefix = "Not readable: "
    if label == "Unreadable" and all(note.startswith(prefix) for note in notes):
        fields = ", ".join(note.removeprefix(prefix) for note in notes)
        return f"Some details couldn't be read: {fields}."
    return "; ".join(notes)


def view(row: DocumentRow) -> dict[str, Any]:
    label, needs_person = STATUS_LABELS.get(row.status, ("Not checked", True))
    suggestion = next_step(row.status, row.result.get("problem"))
    if row.result.get("outcome") == "wrong_document":
        label = "Not a passport"
        suggestion = "Ask the customer to send a passport page."
    reason = _reason(row.result.get("notes"), label)
    return {
        "id": row.id,
        "document": DOCUMENT_LABELS.get(row.document, row.document),
        "customer": row.customer,
        "ref": row.application_ref,
        "walkIn": row.application_ref is None,
        "files": row.files,
        "images": [IMAGE_URL.format(id=row.id, index=i) for i in range(row.files)],
        "receivedAt": row.received_at.astimezone(UTC).isoformat(),
        "status": row.status,
        "statusLabel": label,
        "needsPerson": needs_person,
        "reason": reason,
        "nextStep": suggestion,
        "read": _read(row.result),
        "evidence": _evidence(row.result),
        "checkId": row.result.get("check_id"),
        "checkedBy": row.result.get("model"),
        "ticket": row.ticket_number,
    }


def staff_list(rows: list[DocumentRow]) -> list[dict[str, Any]]:
    """Ones needing a person first, then newest first."""
    ordered = sorted(rows, key=lambda r: r.received_at, reverse=True)
    views = [view(row) for row in ordered]
    return [v for v in views if v["needsPerson"]] + [
        v for v in views if not v["needsPerson"]
    ]


class StaffDocuments(Protocol):
    def list(self) -> list[DocumentRow]: ...

    def image(self, document_id: str, index: int) -> StoredImage | None: ...


LIST = text(
    """
    SELECT d.id, d.type, d.check_status, d.created_at, d.application_ref,
           jsonb_array_length(d.files) AS file_count, d.extracted_fields,
           COALESCE(c.full_name, d.extracted_fields->>'uploader_name') AS customer,
           t.number AS ticket_number
    FROM documents d
    LEFT JOIN applications a ON a.ref = d.application_ref
    LEFT JOIN customers c ON c.id = a.customer_id
    LEFT JOIN tickets t ON t.id = d.ticket_id
    ORDER BY d.check_status IN ('problem', 'expired', 'unreadable', 'received') DESC,
             d.created_at DESC
    LIMIT :limit
    """
)


FILE = text(
    """
    SELECT d.files -> CAST(:index AS int) ->> 'key' AS key,
           d.files -> CAST(:index AS int) ->> 'kind' AS kind
    FROM documents d
    WHERE d.id = :id
    """
)


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None


class PostgresStaffDocuments:
    def __init__(self, engine: Callable[[], Engine] = get_engine) -> None:
        self._engine = engine

    def list(self) -> list[DocumentRow]:
        with self._engine().connect() as connection:
            rows = connection.execute(LIST, {"limit": MAX_ROWS}).mappings().all()
        return [
            DocumentRow(
                id=str(row["id"]),
                document=row["type"],
                status=row["check_status"],
                received_at=row["created_at"],
                files=row["file_count"] or 1,
                application_ref=row["application_ref"],
                customer=row["customer"],
                ticket_number=row["ticket_number"],
                result=row["extracted_fields"] or {},
            )
            for row in rows
        ]

    def image(self, document_id: str, index: int) -> StoredImage | None:
        """The stored file at this position of an upload, or None if there isn't one."""
        upload_id = _uuid(document_id)
        if upload_id is None or index < 0:
            return None
        with self._engine().connect() as connection:
            found = (
                connection.execute(FILE, {"id": upload_id, "index": index})
                .mappings()
                .first()
            )
        if found is None or not found["key"]:
            return None
        return StoredImage(found["key"], found["kind"] or "")
