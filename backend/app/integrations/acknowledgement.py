"""Optional, bounded background delivery to the local acknowledgement workflow."""

import json
import logging
from collections.abc import Callable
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
    ticket_number: str


class AcknowledgementSender(Protocol):
    def submit(self, message: Acknowledgement) -> None: ...


class WebhookSender:
    """One daemon worker and a bounded queue keep network I/O off the chat path.

    Delivery is attempted once. Ambiguous failures are never retried, because Gmail
    may already have accepted the email before the webhook connection failed.
    """

    def __init__(
        self,
        url: str,
        secret: str,
        on_result: Callable[[Acknowledgement, bool], None] | None = None,
        before_send: Callable[[Acknowledgement], bool] | None = None,
    ) -> None:
        self._before_send = before_send
        self._on_result = on_result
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
        self._results: Queue[tuple[Acknowledgement, bool]] = Queue(maxsize=256)
        Thread(
            target=self._run_results, name="bvs-acknowledgement-results", daemon=True
        ).start()
        Thread(target=self._run, name="bvs-acknowledgement", daemon=True).start()

    def submit(self, message: Acknowledgement) -> None:
        try:
            self._queue.put_nowait(message)
        except Full:
            logger.warning("acknowledgement delivery failed reason=queue_full")
            self._record(message, False)

    def _run(self) -> None:
        while True:
            message = self._queue.get()
            sent = False
            claimed = False
            try:
                claimed = True
                if self._before_send is not None and not self._before_send(message):
                    claimed = False
                    continue
                self._send(message)
                sent = True
            except Exception:  # noqa: BLE001 - never expose payloads or HTTP errors
                logger.warning("acknowledgement delivery failed reason=webhook")
            finally:
                if claimed:
                    self._record(message, sent)
                self._queue.task_done()

    def _record(self, message: Acknowledgement, sent: bool) -> None:
        try:
            self._results.put_nowait((message, sent))
        except Full:
            logger.warning("ticket persistence failed reason=result_queue_full")

    def _run_results(self) -> None:
        while True:
            message, sent = self._results.get()
            try:
                if self._on_result is not None:
                    self._on_result(message, sent)
            except Exception:  # noqa: BLE001 - callbacks must not expose payloads or stop worker
                logger.warning("ticket persistence failed reason=acknowledgement")
            finally:
                self._results.task_done()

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
            confirmation = json.loads(response.read(1024))
            if (
                not isinstance(confirmation, dict)
                or confirmation.get("success") is not True
            ):
                raise RuntimeError("Acknowledgement webhook did not confirm delivery")
        finally:
            connection.close()


def acknowledgement_sender(
    settings: Settings,
    on_result: Callable[[Acknowledgement, bool], None] | None = None,
    before_send: Callable[[Acknowledgement], bool] | None = None,
) -> AcknowledgementSender | None:
    if not settings.n8n_ack_webhook_url:
        return None
    if not settings.n8n_webhook_secret.get_secret_value():
        logger.warning("acknowledgement disabled reason=missing_secret")
        return None
    try:
        return WebhookSender(
            settings.n8n_ack_webhook_url,
            settings.n8n_webhook_secret.get_secret_value(),
            on_result,
            before_send,
        )
    except ValueError:
        logger.warning("acknowledgement disabled reason=invalid_configuration")
        return None
