"""Optional, bounded background delivery to the local acknowledgement workflow."""

import json
import logging
from dataclasses import asdict, dataclass, field
from http.client import HTTPConnection, HTTPSConnection
from queue import Full, Queue
from threading import Thread
from typing import Protocol
from urllib.parse import urlsplit

from app.config import Settings

logger = logging.getLogger(__name__)
HEADER_NAME = "X-BVS-Webhook-Secret"
TIMEOUT_SECONDS = 3


@dataclass(frozen=True)
class Acknowledgement:
    email: str = field(repr=False)
    first_name: str = field(repr=False)
    topic: str
    team: str
    reply_time: str


class AcknowledgementSender(Protocol):
    def submit(self, message: Acknowledgement) -> None: ...


class WebhookSender:
    """One daemon worker and a bounded queue keep network I/O off the chat path.

    Delivery is attempted once. Ambiguous failures are never retried, because Gmail
    may already have accepted the email before the webhook connection failed.
    """

    def __init__(self, url: str, secret: str) -> None:
        self._url = urlsplit(url)
        if (
            self._url.scheme not in {"http", "https"}
            or not self._url.hostname
            or self._url.username
            or self._url.password
            or self._url.query
            or self._url.fragment
        ):
            raise ValueError("Invalid acknowledgement webhook URL")
        self._secret = secret
        self._queue: Queue[Acknowledgement] = Queue(maxsize=256)
        Thread(target=self._run, name="bvs-acknowledgement", daemon=True).start()

    def submit(self, message: Acknowledgement) -> None:
        try:
            self._queue.put_nowait(message)
        except Full:
            logger.warning("acknowledgement delivery failed reason=queue_full")

    def _run(self) -> None:
        while True:
            message = self._queue.get()
            try:
                self._send(message)
            except Exception:  # noqa: BLE001 - never expose payloads or HTTP errors
                logger.warning("acknowledgement delivery failed reason=webhook")
            finally:
                self._queue.task_done()

    def _send(self, message: Acknowledgement) -> None:
        connection_type = (
            HTTPSConnection if self._url.scheme == "https" else HTTPConnection
        )
        connection = connection_type(
            self._url.hostname, self._url.port, timeout=TIMEOUT_SECONDS
        )
        try:
            connection.request(
                "POST",
                self._url.path or "/",
                body=json.dumps(asdict(message)),
                headers={"Content-Type": "application/json", HEADER_NAME: self._secret},
            )
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError("Acknowledgement webhook rejected request")
        finally:
            connection.close()


def acknowledgement_sender(settings: Settings) -> AcknowledgementSender | None:
    if not settings.n8n_ack_webhook_url:
        return None
    if not settings.n8n_webhook_secret.get_secret_value():
        logger.warning("acknowledgement disabled reason=missing_secret")
        return None
    try:
        return WebhookSender(
            settings.n8n_ack_webhook_url,
            settings.n8n_webhook_secret.get_secret_value(),
        )
    except ValueError:
        logger.warning("acknowledgement disabled reason=invalid_configuration")
        return None
