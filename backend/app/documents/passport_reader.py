"""Nova Pro reads the passport files: one call, every file labelled, fields per file.

Only reads; app.documents.passport_rules decides. Logs model, tokens and latency only,
never what was read.
"""

import json
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from typing import Any, Literal, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image
from pydantic import BaseModel, ValidationError, field_validator

from app.documents.passport_rules import DocumentType, PageReading, PrintedFields
from app.documents.upload_gate import FileKind
from app.observability.ai_metrics import ai_failure, observe_ai_call

logger = logging.getLogger(__name__)

# Bedrock Converse limits for inline images (3.75 MB, 8000 px); PDFs share a budget.
MAX_IMAGE_BYTES = 3_500_000
MAX_IMAGE_SIDE = 4000
MAX_TOTAL_BYTES = 20_000_000
MAX_OUTPUT_TOKENS = 1500

SYSTEM = (
    "You read identity documents for a visa centre. Report only what is clearly "
    "printed. Never guess, infer or copy a value from one place to fill another: if a "
    "field is not clearly printed on that file, use null."
)
PROMPT = """Each file above is labelled "File N". For EACH file, report what it is and
what is printed on it. Reply with JSON only, no prose:
{"files": [{"file": 1,
  "document_type": "passport" | "visa" | "emirates-id" | "other" | "unreadable",
  "full_name": string or null,
  "passport_number": string or null,
  "nationality": string or null,
  "nationality_code": 3-letter country code printed in its own field, or null,
  "date_of_birth": "YYYY-MM-DD" or null,
  "expiry_date": "YYYY-MM-DD" or null,
  "mrz_line_1": string or null,
  "mrz_line_2": string or null}]}
Use "unreadable" when the file is too blurry, dark or cut off to tell. Use "other" for
anything readable that is not a passport, visa or Emirates ID. Printed fields come from
the printed labels on the page, not from the two machine-readable lines at the bottom.
The mrz lines are those two lines copied exactly, including every < character."""


class ReadFailed(RuntimeError):
    """Nova could not give a usable reading (timeout, error, bad reply, too large)."""


class ConverseClient(Protocol):
    def converse(self, **kwargs: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ReadableFile:
    kind: FileKind
    data: bytes


class _FileReading(BaseModel):
    file: int
    document_type: str = "unreadable"
    full_name: str | None = None
    passport_number: str | None = None
    nationality: str | None = None
    nationality_code: str | None = None
    date_of_birth: date | None = None
    expiry_date: date | None = None
    mrz_line_1: str | None = None
    mrz_line_2: str | None = None

    @field_validator("date_of_birth", "expiry_date", mode="before")
    @classmethod
    def _date_or_none(cls, value: object) -> object:
        """A date Nova wrote in another shape counts as not read, not as an error."""
        if isinstance(value, str):
            try:
                return date.fromisoformat(value.strip())
            except ValueError:
                return None
        return value

    def page(self) -> PageReading:
        kinds: tuple[DocumentType, ...] = (
            "passport",
            "visa",
            "emirates-id",
            "other",
            "unreadable",
        )
        kind = self.document_type if self.document_type in kinds else "other"
        lines = (self.mrz_line_1, self.mrz_line_2)
        mrz = (lines[0], lines[1]) if lines[0] and lines[1] else None
        printed = PrintedFields(
            full_name=_text(self.full_name),
            passport_number=_text(self.passport_number),
            nationality=_text(self.nationality),
            nationality_code=_text(self.nationality_code),
            date_of_birth=self.date_of_birth,
            expiry_date=self.expiry_date,
        )
        return PageReading(kind, printed, mrz)  # type: ignore[arg-type]


class _Reply(BaseModel):
    files: list[_FileReading]


class NovaPassportReader:
    def __init__(self, client: ConverseClient, model_id: str) -> None:
        self._client = client
        self._model_id = model_id

    def read(self, files: Sequence[ReadableFile]) -> tuple[PageReading, ...]:
        content = _content(files)
        started = time.perf_counter()
        try:
            with observe_ai_call("passport-reading"):
                response = self._client.converse(
                    modelId=self._model_id,
                    system=[{"text": SYSTEM}],
                    messages=[{"role": "user", "content": content}],
                    inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0},
                )
                latency_ms = round((time.perf_counter() - started) * 1000)
        except (BotoCoreError, ClientError) as exc:
            raise ReadFailed(type(exc).__name__) from exc
        try:
            usage = response.get("usage", {})
            logger.info(
                "passport read model=%s files=%d input_tokens=%s output_tokens=%s "
                "latency_ms=%d",
                self._model_id,
                len(files),
                usage.get("inputTokens"),
                usage.get("outputTokens"),
                latency_ms,
            )
            return _pages(response, len(files))
        except (ReadFailed, AttributeError, TypeError, ValueError):
            ai_failure("passport-reading", "bad_answer")
            raise


def nova_passport_reader(
    region: str, model_id: str, timeout_seconds: int
) -> NovaPassportReader:
    """One attempt with a hard deadline: a slow check falls back to "received"."""
    config = Config(
        connect_timeout=3,
        read_timeout=timeout_seconds,
        retries={"total_max_attempts": 1, "mode": "standard"},
    )
    client = boto3.client("bedrock-runtime", region_name=region, config=config)
    return NovaPassportReader(client, model_id)


def _content(files: Sequence[ReadableFile]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    total = 0
    for number, file in enumerate(files, start=1):
        blocks.append({"text": f"File {number}:"})
        if file.kind == "pdf":
            data = file.data
            blocks.append(
                {
                    "document": {
                        "format": "pdf",
                        "name": f"file{number}",
                        "source": {"bytes": data},
                    }
                }
            )
        else:
            data, image_format = _fit_image(file)
            blocks.append(
                {"image": {"format": image_format, "source": {"bytes": data}}}
            )
        total += len(data)
    if total > MAX_TOTAL_BYTES:
        raise ReadFailed("too_large")
    blocks.append({"text": PROMPT})
    return blocks


def _fit_image(file: ReadableFile) -> tuple[bytes, Literal["png", "jpeg"]]:
    """Shrink big photos to what Bedrock accepts; small ones go as they are."""
    image_format: Literal["png", "jpeg"] = "png" if file.kind == "png" else "jpeg"
    with Image.open(BytesIO(file.data)) as image:
        is_small = max(image.size) <= MAX_IMAGE_SIDE
        if is_small and len(file.data) <= MAX_IMAGE_BYTES:
            return file.data, image_format
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        out = BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue(), "jpeg"


def _pages(response: dict[str, Any], count: int) -> tuple[PageReading, ...]:
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    text = "".join(block.get("text", "") for block in blocks)
    try:
        reply = _Reply.model_validate(
            json.loads(text[text.find("{") : text.rfind("}") + 1])
        )
    except (ValueError, ValidationError) as exc:
        raise ReadFailed("bad_reply") from exc
    by_file = {reading.file: reading.page() for reading in reply.files}
    return tuple(by_file.get(n, PageReading("unreadable")) for n in range(1, count + 1))


def _text(value: str | None) -> str | None:
    cleaned = " ".join(value.split()) if value else ""
    return cleaned or None
