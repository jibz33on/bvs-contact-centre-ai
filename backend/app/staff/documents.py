"""The staff Documents list: every upload with what the check found, safe to show.

The staff pages have no login yet, so this view never includes the image, the S3
keys, the date of birth or the full passport number. The name, nationality and expiry
are shown because staff need them to see why a check passed or failed.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import Engine, text

from app.chat.triage import DOCUMENT_TRIAGE
from app.integrations.db import get_engine

# Needing a person first, so an old upload awaiting review is never cut off.
MAX_ROWS = 200
HIDDEN = "•••"
SHOWN_EACH_END = 2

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
    "unreadable": "The customer was asked for a clearer photo. If none comes, check it by hand.",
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


def mask_number(number: str | None) -> str | None:
    """P1•••67: enough to match a passport in hand, not enough to copy it."""
    if not number:
        return None
    if len(number) <= SHOWN_EACH_END * 2:
        return HIDDEN
    return f"{number[:SHOWN_EACH_END]}{HIDDEN}{number[-SHOWN_EACH_END:]}"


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
        "passportNumber": mask_number(fields.get("passport_number")),
        "nationality": fields.get("nationality"),
        "expiryDate": fields.get("expiry_date"),
    }


def view(row: DocumentRow) -> dict[str, Any]:
    label, needs_person = STATUS_LABELS.get(row.status, ("Not checked", True))
    suggestion = next_step(row.status, row.result.get("problem"))
    if row.result.get("outcome") == "wrong_document":
        label = "Not a passport"
        suggestion = "Ask the customer to send a passport page."
    notes = row.result.get("notes")
    reason = "; ".join(notes) if isinstance(notes, list) and notes else label
    return {
        "id": row.id,
        "document": DOCUMENT_LABELS.get(row.document, row.document),
        "customer": row.customer,
        "ref": row.application_ref,
        "files": row.files,
        "receivedAt": row.received_at.astimezone(UTC).isoformat(),
        "status": row.status,
        "statusLabel": label,
        "needsPerson": needs_person,
        "reason": reason,
        "nextStep": suggestion,
        "read": _read(row.result),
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


LIST = text(
    """
    SELECT d.id, d.type, d.check_status, d.created_at, d.application_ref,
           jsonb_array_length(d.files) AS file_count, d.extracted_fields,
           c.full_name AS customer, t.number AS ticket_number
    FROM documents d
    LEFT JOIN applications a ON a.ref = d.application_ref
    LEFT JOIN customers c ON c.id = a.customer_id
    LEFT JOIN tickets t ON t.id = d.ticket_id
    ORDER BY d.check_status IN ('problem', 'expired', 'unreadable', 'received') DESC,
             d.created_at DESC
    LIMIT :limit
    """
)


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
