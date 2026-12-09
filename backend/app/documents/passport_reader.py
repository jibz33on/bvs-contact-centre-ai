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
from PIL import Image, ImageOps
from pydantic import BaseModel, ValidationError, field_validator

from app.documents.passport_rules import (
    REQUIRED,
    DocumentType,
    Obstruction,
    PageReading,
    PrintedFields,
)
from app.documents.upload_gate import FileKind
from app.observability.ai_metrics import ai_failure, observe_ai_call

logger = logging.getLogger(__name__)

# Bedrock Converse limits for inline images (3.75 MB, 8000 px); PDFs share a budget.
MAX_IMAGE_BYTES = 3_500_000
MAX_IMAGE_SIDE = 4000
MAX_TOTAL_BYTES = 20_000_000
MAX_OUTPUT_TOKENS = 1500
CONFIDENCE_FIELDS = frozenset(
    {"full_name", "passport_number", "nationality", "date_of_birth", "expiry_date"}
)
CONFIDENCE_LEVELS = frozenset({"high", "medium", "low"})
EXIF_ORIENTATION = 0x0112

SYSTEM = (
    "You read identity documents for a visa centre. Report only what is clearly "
    "printed. Never guess, infer or copy a value from one place to fill another: if a "
    "field is not clearly printed on that file, use null."
)
PROMPT = """Each file above is labelled "File N". For EACH file, report what it is and
what is printed on it. Reply with JSON only, no prose:
{"files": [{"file": 1,
  "document_type": "passport" | "visa" | "emirates-id" | "other" | "unreadable",
  "surname": string or null,
  "given_names": string or null,
  "full_name": string or null,
  "passport_number": string or null,
  "nationality": string or null,
  "nationality_code": 3-letter country code printed in its own field, or null,
  "date_of_birth": "YYYY-MM-DD" or null,
  "issue_date": "YYYY-MM-DD" or null,
  "expiry_date": "YYYY-MM-DD" or null,
  "mrz_line_1": string or null,
  "mrz_line_2": string or null,
  "visibility": {"full_name": "covered" | "unreadable", "passport_number": ...,
                 "nationality": ..., "date_of_birth": ..., "expiry_date": ..., "mrz": ...},
  "confidence": {"full_name": "high" | "medium" | "low", "passport_number": ...,
                 "nationality": ..., "date_of_birth": ..., "expiry_date": ...}}]}
Use "unreadable" when the file is too blurry, dark or cut off to tell. Use "other" for
anything readable that is not a passport, visa or Emirates ID. Printed fields come from
the printed labels on the page, not from the two machine-readable lines at the bottom.
Inspect each labelled value before transcribing it. If any part is masked or physically
covered, mark that field "covered". If blur, glare, poor contrast or cropping prevents
a complete reading, mark it "unreadable". For either status,
return null for the value, even if a partial value is visible. Omit readable fields
from visibility. Do not infer a missing day, complete digits or borrow values from
another label. If either MRZ line is covered or unreadable, mark "mrz" with that
status and return null for both lines.
mrz_line_1 and mrz_line_2 are the two lines of code at the very bottom of the photo
page. Copy them character by character exactly as printed: never correct, shorten or
summarise them. On a passport each line is exactly 44 characters, using only A-Z, 0-9
and the filler <. Line 1: P, a filler or type letter, the 3-letter issuing country,
then SURNAME<<GIVEN<NAMES, padded with < to 44. Line 2: the passport number (padded with
< to 9), its check digit, the 3-letter nationality, birth date YYMMDD, its check digit,
sex (M, F or <), expiry date YYMMDD, its check digit, optional data padded with <, then
two final check digits. Keep every digit, including each check digit. Count the < fillers
carefully. If a line is cut off or hidden, use null for it rather than a partial line.
surname and given_names are copied from their own labelled fields, every word, even
words that do not look like a name (specimen passports print surnames such as
"SPECIMEN"). full_name is the given names then the surname. Count repeated digits in
the passport number carefully.
The date of issue and the date of expiry are often printed side by side: read each
from its own label. The expiry date is later than the issue date, usually by 5 or 10
years.
Write every value as a JSON string, including all-digit passport numbers.
confidence is how sure you are that you read each printed field correctly: "high" when
it is sharp and unambiguous, "medium" when some characters are hard to read, "low" when
you are unsure. Leave out fields you set to null."""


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
    surname: str | None = None
    given_names: str | None = None
    full_name: str | None = None
    passport_number: str | None = None
    nationality: str | None = None
    nationality_code: str | None = None
    date_of_birth: date | None = None
    expiry_date: date | None = None
    mrz_line_1: str | None = None
    mrz_line_2: str | None = None
    confidence: dict[str, str] = {}
    visibility: dict[str, Obstruction] = {}

    @field_validator("visibility", mode="before")
    @classmethod
    def _known_visibility(cls, value: object) -> object:
        if not isinstance(value, dict):
            return {}
        return {
            name: status
            for name, status in value.items()
            if name in (*REQUIRED, "mrz") and status in ("covered", "unreadable")
        }

    @field_validator(
        "document_type",
        "surname",
        "given_names",
        "full_name",
        "passport_number",
        "nationality",
        "nationality_code",
        "mrz_line_1",
        "mrz_line_2",
        mode="before",
    )
    @classmethod
    def _text_or_none(cls, value: object) -> object:
        """Real passports: an all-digit number may come back as a JSON number, a name
        as a list of words. Anything else that isn't text counts as not read."""
        if value is None or isinstance(value, str):
            return value
        if isinstance(value, bool):
            return None
        if isinstance(value, int | float):
            return str(value)
        if isinstance(value, list) and all(isinstance(part, str) for part in value):
            return " ".join(value)
        return None

    @field_validator("confidence", mode="before")
    @classmethod
    def _known_levels(cls, value: object) -> object:
        """Keep only "high" / "medium" / "low" for the fields we show; ignore the rest."""
        if not isinstance(value, dict):
            return {}
        levels = {}
        for name, level in value.items():
            if name in CONFIDENCE_FIELDS and isinstance(level, str):
                cleaned = level.strip().lower()
                if cleaned in CONFIDENCE_LEVELS:
                    levels[name] = cleaned
        return levels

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
        code = _text(self.nationality_code)
        printed = PrintedFields(
            full_name=self._name(),
            passport_number=_passport_number(self.passport_number, code),
            nationality=_text(self.nationality),
            nationality_code=code,
            date_of_birth=self.date_of_birth,
            expiry_date=self.expiry_date,
        )
        return PageReading(kind, printed, mrz, self.confidence, self.visibility)  # type: ignore[arg-type]

    def _name(self) -> str | None:
        """Given names then surname, each copied from its own labelled field: asked for
        separately, Nova keeps surnames it would drop from a single full name."""
        surname, given = _text(self.surname), _text(self.given_names)
        if surname and given:
            return f"{given} {surname}"
        return _text(self.full_name)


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
    """Turn phone photos upright and shrink big ones to what Bedrock accepts; small,
    upright ones go as they are. Phones store photos sideways with an EXIF "rotate"
    tag that Nova ignores, so without this it reads the passport on its side."""
    image_format: Literal["png", "jpeg"] = "png" if file.kind == "png" else "jpeg"
    with Image.open(BytesIO(file.data)) as image:
        is_upright = image.getexif().get(EXIF_ORIENTATION, 1) == 1
        is_small = max(image.size) <= MAX_IMAGE_SIDE
        if is_upright and is_small and len(file.data) <= MAX_IMAGE_BYTES:
            return file.data, image_format
        upright = ImageOps.exif_transpose(image)
        upright.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        out = BytesIO()
        upright.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue(), "jpeg"


def _pages(response: dict[str, Any], count: int) -> tuple[PageReading, ...]:
    blocks = response.get("output", {}).get("message", {}).get("content", [])
    text = "".join(block.get("text", "") for block in blocks)
    try:
        parsed = json.loads(text[text.find("{") : text.rfind("}") + 1])
        if (
            isinstance(parsed, dict)
            and "files" not in parsed
            and "document_type" in parsed
        ):
            parsed = {"files": [{"file": 1, **parsed}]}  # one file, no wrapper
        reply = _Reply.model_validate(parsed)
    except ValidationError as exc:
        # Field names only, never values: what Nova read is customer data.
        where = sorted({".".join(str(part) for part in e["loc"]) for e in exc.errors()})
        logger.warning("passport reply rejected reason=shape fields=%s", where)
        raise ReadFailed("bad_reply") from exc
    except ValueError as exc:
        logger.warning("passport reply rejected reason=not_json")
        raise ReadFailed("bad_reply") from exc
    by_file = {reading.file: reading.page() for reading in reply.files}
    return tuple(by_file.get(n, PageReading("unreadable")) for n in range(1, count + 1))


def _text(value: str | None) -> str | None:
    cleaned = " ".join(value.split()) if value else ""
    return cleaned or None


def _passport_number(value: str | None, nationality_code: str | None) -> str | None:
    number = _text(value)
    compact = (number or "").replace(" ", "").casefold()
    code = (nationality_code or "").replace(" ", "").casefold()
    if len(compact) < 5 or compact == code:
        return None
    return number
