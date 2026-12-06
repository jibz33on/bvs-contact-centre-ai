"""Round 1 of document processing: the gate every upload passes before it is saved.

Only up to 4 real PDF, PNG or JPEG files, each up to 10 MB and 4 pages in total, get
through. The type comes from the file's first bytes, never its name, so a Word file
renamed to passport.jpg is still rejected. Nothing here reads what the document says.
"""

import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from typing import Literal

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_FILES = 4
MAX_PAGES = 4
MAX_FILE_BYTES = 10 * 1024 * 1024

FileKind = Literal["pdf", "png", "jpeg"]
RejectReason = Literal[
    "no_files",
    "too_many_files",
    "empty",
    "too_large",
    "wrong_type",
    "unreadable",
    "too_many_pages",
]

_SIGNATURES: tuple[tuple[bytes, FileKind], ...] = (
    (b"%PDF-", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
)
CONTENT_TYPES: dict[FileKind, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
}
EXTENSIONS: dict[FileKind, str] = {"pdf": ".pdf", "png": ".png", "jpeg": ".jpg"}
_IMAGE_FORMATS: dict[FileKind, str] = {"png": "PNG", "jpeg": "JPEG"}
_BROKEN_IMAGE = (
    OSError,
    SyntaxError,
    ValueError,
    Image.DecompressionBombError,
    Image.DecompressionBombWarning,
)


@dataclass(frozen=True)
class IncomingFile:
    name: str
    data: bytes


@dataclass(frozen=True)
class AcceptedFile:
    name: str
    data: bytes
    kind: FileKind
    pages: int

    @property
    def content_type(self) -> str:
        return CONTENT_TYPES[self.kind]


@dataclass(frozen=True)
class Rejection:
    reason: RejectReason
    # The customer's own file name, shown back to them so they know which one failed.
    file_name: str | None = None


def check_upload(files: Sequence[IncomingFile]) -> tuple[AcceptedFile, ...] | Rejection:
    """Every file accepted, or the first reason the upload can't be taken."""
    if not files:
        return Rejection("no_files")
    if len(files) > MAX_FILES:
        return Rejection("too_many_files")
    accepted: list[AcceptedFile] = []
    for incoming in files:
        result = _check_file(incoming)
        if isinstance(result, Rejection):
            return result
        accepted.append(result)
    if sum(file.pages for file in accepted) > MAX_PAGES:
        return Rejection("too_many_pages")
    return tuple(accepted)


def _check_file(incoming: IncomingFile) -> AcceptedFile | Rejection:
    data, name = incoming.data, incoming.name
    if not data:
        return Rejection("empty", name)
    if len(data) > MAX_FILE_BYTES:
        return Rejection("too_large", name)
    kind = _kind_of(data)
    if kind is None:
        return Rejection("wrong_type", name)
    pages = _pdf_pages(data) if kind == "pdf" else _image_pages(data, kind)
    if pages is None:
        return Rejection("unreadable", name)
    return AcceptedFile(name, data, kind, pages)


def _kind_of(data: bytes) -> FileKind | None:
    return next((kind for magic, kind in _SIGNATURES if data.startswith(magic)), None)


def _pdf_pages(data: bytes) -> int | None:
    """Page count, or None for a broken, empty or password-protected PDF."""
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            return None
        pages = len(reader.pages)
    except (PyPdfError, ValueError, KeyError, TypeError, OSError):
        return None
    return pages or None


def _image_pages(data: bytes, kind: FileKind) -> int | None:
    """1 for an image that really opens as the type its bytes claim, otherwise None."""
    try:
        with warnings.catch_warnings():
            # A decompression-bomb warning means a hostile image: treat it as unreadable.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format != _IMAGE_FORMATS[kind]:
                    return None
                image.verify()
    except _BROKEN_IMAGE:
        return None
    return 1
