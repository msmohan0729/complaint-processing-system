"""Document ingestion: discover files in the data folder and extract their text."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".docx"}


class DocumentLoadError(Exception):
    """Raised when a file cannot be read or contains no usable text."""


@dataclass(frozen=True)
class LoadedDocument:
    """A file's path together with the cleaned text extracted from it."""

    path: Path
    text: str

    @property
    def file_name(self) -> str:
        return self.path.name

def output_stem_for(path: Path) -> str:
    """complaint_001.pdf -> complaint_001_pdf (avoids clashes between same-named files)."""
    return f"{path.stem}_{path.suffix.lstrip('.').lower()}"


def source_fingerprint(path: Path) -> str:
    """Hash a document's content, so --skip-existing can tell when it has changed."""
    # Git may check .txt files out with CRLF or LF, so ignore that difference.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def list_documents(data_dir: Path) -> list[Path]:
    """Return supported files in data_dir (sorted); log and skip everything else."""
    if not data_dir.is_dir():
        raise FileNotFoundError(f"Data folder not found: {data_dir}")

    documents: list[Path] = []
    for path in sorted(data_dir.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            documents.append(path)
        else:
            logger.warning("Skipping unsupported file type: %s", path.name)
    return documents


def _read_txt(path: Path) -> str:
    """Read a text file as UTF-8, falling back to Latin-1 for files saved in an older encoding."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        # Older Windows tools (e.g. Notepad's "ANSI") don't save as UTF-8.
        return path.read_text(encoding="latin-1")


def _read_pdf(path: Path) -> str:
    """Join the text of every page of a PDF. Raises DocumentLoadError for password-protected files."""
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise DocumentLoadError("PDF is password protected")
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _read_docx(path: Path) -> str:
    """Read a Word file's paragraphs, then its tables, one row per line with cells separated by ' | '."""
    doc = DocxDocument(str(path))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


_READERS = {".txt": _read_txt, ".pdf": _read_pdf, ".docx": _read_docx}


def load_document(path: Path, max_chars: int) -> LoadedDocument:
    """Extract text from a single document. Raises DocumentLoadError on any failure."""
    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        raise DocumentLoadError(f"Unsupported file type: {path.suffix}")

    try:
        text = reader(path)
    except DocumentLoadError:
        raise
    except Exception as exc:  # corrupt files raise many different library errors
        raise DocumentLoadError(f"Could not read {path.name}: {type(exc).__name__}: {exc}") from exc

    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not text:
        raise DocumentLoadError(f"No extractable text in {path.name} (empty or scanned image?)")

    if len(text) > max_chars:
        logger.warning("%s truncated from %d to %d characters", path.name, len(text), max_chars)
        text = text[:max_chars]

    return LoadedDocument(path=path, text=text)
