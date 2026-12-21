"""Safe file -> text conversion with explicit, user-readable errors."""
from __future__ import annotations

import hashlib
import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import config


class ParseError(Exception):
    """A file could not be used. The message is shown to the user as-is."""


@dataclass
class ParsedFile:
    filename: str
    text: str
    sha256: str


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise ParseError("PDF is password-protected. Upload an unlocked copy.") from exc
        pages = reader.pages[:15]  # resumes beyond 15 pages are not resumes
        return "\n".join((p.extract_text() or "") for p in pages)
    except ParseError:
        raise
    except (PdfReadError, ValueError, KeyError, Exception) as exc:  # noqa: BLE001
        raise ParseError("PDF looks damaged and could not be read. Re-export it and try again.") from exc


def _docx_text(data: bytes) -> str:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError, Exception) as exc:  # noqa: BLE001
        raise ParseError("Word file could not be opened. Save it again as .docx and retry.") from exc
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def _txt_text(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ParseError("Text file encoding is not supported. Save it as UTF-8.")


def _check_signature(ext: str, data: bytes) -> None:
    """Reject files whose content does not match their extension."""
    if ext == ".pdf" and not data[:1024].lstrip().startswith(b"%PDF"):
        raise ParseError("File is named .pdf but is not a PDF.")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise ParseError("File is named .docx but is not a Word document. Old .doc files are not supported.")
    if ext == ".txt" and b"\x00" in data[:2048] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ParseError("File is named .txt but contains binary data.")


def parse_file(filename: str, data: bytes) -> ParsedFile:
    name = Path(filename or "resume").name[:120]
    ext = Path(name).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise ParseError(f"Unsupported file type '{ext or 'none'}'. Use PDF, DOCX or TXT.")
    if not data:
        raise ParseError("File is empty.")
    if len(data) > config.MAX_FILE_BYTES:
        raise ParseError(f"File is larger than {config.MAX_FILE_MB:g} MB.")
    _check_signature(ext, data)

    text = {".pdf": _pdf_text, ".docx": _docx_text, ".txt": _txt_text}[ext](data)
    text = text.replace("\x00", "").strip()
    if len(text) < config.MIN_RESUME_CHARS:
        raise ParseError(
            "Almost no readable text found. If this is a scanned PDF, upload a text-based version."
        )
    return ParsedFile(filename=name, text=text, sha256=hashlib.sha256(text.encode()).hexdigest())
