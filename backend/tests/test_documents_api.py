"""POST /api/documents: files from the chat's upload button, as a chat turn."""

from collections.abc import Iterator
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.documents.passport_check import PassportChecker
from app.documents.repository import InMemoryDocumentRepository
from app.documents.service import DocumentIntake
from app.main import app
from app.routes import documents
from app.routes.chat import get_chat_service
from tests import document_files as files
from tests.passport_samples import GOOD, page
from tests.test_document_intake import FakeStorage

pytestmark = pytest.mark.unit


@pytest.fixture
def storage(client: TestClient) -> Iterator[FakeStorage]:
    fake = FakeStorage()
    intake = DocumentIntake(fake, InMemoryDocumentRepository())
    app.dependency_overrides[documents.get_document_intake] = lambda: intake
    yield fake


def say(client: TestClient, message: str, session: str | None = None) -> str:
    body = {"message": message, "clientMessageId": str(uuid4())}
    if session:
        body["sessionId"] = session
    response = client.post("/api/chat", json=body)
    assert response.status_code == 200
    return response.json()["sessionId"]


def offered_session(client: TestClient) -> str:
    session = say(client, "Omar Haddad, BVS-10102")
    say(client, "Can I send you my passport?", session)
    return session


def upload(client: TestClient, session: str, *parts: tuple[str, bytes, str]):
    return client.post(
        "/api/documents",
        data={"sessionId": session},
        files=[("files", part) for part in parts],
    )


def test_upload_returns_the_chat_reply(
    client: TestClient, storage: FakeStorage
) -> None:
    session = offered_session(client)

    response = upload(
        client,
        session,
        ("front.jpg", files.jpeg(), "image/jpeg"),
        ("scan.pdf", files.pdf(pages=2), "application/pdf"),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["sessionId"] == session
    assert "I've received your passport (2 files)" in body["reply"]
    assert body["understood"]["intent"] == "upload"
    assert len(storage.saved) == 2
    assert UUID(body["documentId"])  # so the chat can link to it on the staff page


def test_a_rejected_upload_has_no_document_id(
    client: TestClient, storage: FakeStorage
) -> None:
    session = offered_session(client)

    response = upload(client, session, ("notes.txt", b"hello", "text/plain"))

    assert response.status_code == 200
    assert response.json()["documentId"] is None
    assert not storage.saved


def test_upload_without_an_open_offer_is_refused(
    client: TestClient, storage: FakeStorage
) -> None:
    session = say(client, "Omar Haddad, BVS-10102")

    response = upload(client, session, ("front.jpg", files.jpeg(), "image/jpeg"))

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "no_upload_offer"
    assert not storage.saved


def test_upload_for_an_unknown_chat_is_refused(
    client: TestClient, storage: FakeStorage
) -> None:
    response = upload(client, str(uuid4()), ("front.jpg", files.jpeg(), "image/jpeg"))

    assert response.status_code == 409


def test_a_rejected_file_gets_a_chat_reply_not_an_error(
    client: TestClient, storage: FakeStorage
) -> None:
    session = offered_session(client)

    response = upload(client, session, ("notes.docx", files.WORD, "image/jpeg"))

    assert response.status_code == 200
    assert "isn't a PDF, PNG or JPEG" in response.json()["reply"]
    assert response.json()["actions"][0]["type"] == "requestUpload"


def test_more_than_four_files_are_refused_without_reading_them(
    client: TestClient, storage: FakeStorage
) -> None:
    session = offered_session(client)

    response = upload(
        client, session, *[(f"{n}.jpg", files.jpeg(), "image/jpeg") for n in range(5)]
    )

    assert response.status_code == 200
    assert "more than 4 files" in response.json()["reply"]
    assert not storage.saved


@pytest.mark.parametrize("body", [{}, {"sessionId": "not-a-uuid"}])
def test_a_malformed_request_gets_a_plain_error(
    client: TestClient, storage: FakeStorage, body: dict[str, str]
) -> None:
    response = client.post("/api/documents", data=body)

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid upload request"}


def test_uploads_are_unavailable_without_a_bucket(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.integrations.storage import StorageConfigError

    def no_bucket() -> None:
        raise StorageConfigError("S3_DOCUMENT_BUCKET must be set")

    monkeypatch.setattr(documents, "_intake", no_bucket)
    session = offered_session(client)

    response = upload(client, session, ("front.jpg", files.jpeg(), "image/jpeg"))

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "uploads_unavailable"


def test_the_endpoint_checks_a_passport_when_a_checker_is_set_up(
    client: TestClient, storage: FakeStorage
) -> None:
    owner_page = page(replace(GOOD, full_name="OMAR HADDAD"), None)
    checker = PassportChecker(
        type("Reader", (), {"read": lambda self, upload: (owner_page,)})(),
        storage,
        InMemoryDocumentRepository(),
        get_chat_service().applications,
        "nova-test",
    )
    app.dependency_overrides[documents.get_passport_checker] = lambda: checker
    session = offered_session(client)

    response = upload(client, session, ("front.jpg", files.jpeg(), "image/jpeg"))

    assert response.status_code == 200
    assert "I've checked your passport" in response.json()["reply"]
