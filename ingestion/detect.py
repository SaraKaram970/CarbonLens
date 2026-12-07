"""Detect a file's type from its leading bytes, falling back to its extension.

Content sniffing comes first so a mislabelled upload (e.g. a CSV saved as
``.xlsx``) is caught instead of crashing the wrong reader.
"""

from __future__ import annotations

from pathlib import Path
import zipfile

from ingestion.models import FileKind


_EXTENSIONS: dict[str, FileKind] = {
    ".pdf": "pdf",
    ".xlsx": "xlsx", ".xlsm": "xlsx",
    ".xls": "xls",
    ".csv": "csv", ".tsv": "csv",
    ".docx": "docx",
    ".txt": "txt", ".md": "txt", ".log": "txt",
    ".json": "json",
    ".xml": "xml",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".tif": "image", ".tiff": "image",
    ".bmp": "image",
    ".zip": "zip",
}


def _sniff_zip(path: Path) -> FileKind:
    """xlsx and docx are ZIP containers; look inside to tell them apart."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return "unknown"
    if "xl/workbook.xml" in names:
        return "xlsx"
    if "word/document.xml" in names:
        return "docx"
    return "zip"


def detect_kind(path: str | Path) -> FileKind:
    path = Path(path)
    try:
        with path.open("rb") as handle:
            head = handle.read(512)
    except OSError:
        return "unknown"

    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        return _sniff_zip(path)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):  # OLE2: legacy .xls / .doc
        return "xls" if path.suffix.lower() == ".xls" else "unknown"
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or head[:4] in (
        b"II*\x00", b"MM\x00*"
    ) or head.startswith(b"BM"):
        return "image"

    by_extension = _EXTENSIONS.get(path.suffix.lower(), "unknown")
    stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if by_extension in ("json", "xml", "csv", "txt"):
        return by_extension
    if stripped.startswith((b"{", b"[")):
        return "json"
    if stripped.startswith(b"<"):
        return "xml"
    if by_extension != "unknown":
        # Extension claims a binary format but the bytes do not match it.
        return "unknown" if by_extension in ("pdf", "xlsx", "docx", "image", "zip") else by_extension
    try:
        head.decode("utf-8")
        return "txt"
    except UnicodeDecodeError:
        return "unknown"
