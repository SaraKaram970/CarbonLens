"""Streaming readers for every supported upload format.

Each reader is a generator of :data:`~ingestion.models.Block` objects so large
files are processed page by page, sheet by sheet or chunk by chunk. A reader
never raises for a bad file: it yields a :class:`ReadIssue` instead, so one
corrupt upload does not stop the rest of the batch.

Optional dependencies (pdfplumber, pytesseract, python-docx, xlrd) are imported
lazily; when one is missing the affected file gets a clear ReadIssue.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from typing import Any, Iterator
import xml.etree.ElementTree as ET
import zipfile

from pydantic import BaseModel

from ingestion.detect import detect_kind
from ingestion.models import Block, FileKind, ReadIssue, SourceRef, TableBlock, TextBlock


class ReadLimits(BaseModel):
    """Guards against huge or hostile uploads."""

    max_rows_per_table: int = 200_000
    max_text_chars_per_block: int = 20_000
    max_json_bytes: int = 50 * 1024 * 1024
    max_zip_members: int = 500
    max_zip_total_uncompressed: int = 2 * 1024 * 1024 * 1024
    max_zip_depth: int = 2
    ocr_language: str = "eng"
    ocr_dpi: int = 200


def _issue(source: SourceRef, message: str, severity: str = "error") -> ReadIssue:
    return ReadIssue(severity=severity, message=message, source=source)


def _cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _rows_to_tables(
    rows: Iterator[list[Any]], source: SourceRef, limits: ReadLimits
) -> Iterator[Block]:
    """Split a sheet/CSV row stream into tables at blank-row gaps.

    The first non-empty row of each region becomes the header. Rows are kept
    with their original row numbers via ``first_data_row``.
    """
    header: list[str] | None = None
    body: list[list[Any]] = []
    header_row = 0
    count = 0

    def flush() -> Iterator[Block]:
        if header is not None and (body or any(header)):
            yield TableBlock(
                header=header,
                rows=body,
                source=source.model_copy(update={"row": header_row, "method": "table"}),
                first_data_row=header_row + 1,
            )

    for row_number, raw in enumerate(rows, start=1):
        count += 1
        if count > limits.max_rows_per_table:
            yield _issue(
                source,
                f"Stopped after {limits.max_rows_per_table} rows; remaining rows were not read.",
                "warning",
            )
            break
        row = [_cell(v) for v in raw]
        while row and row[-1] is None:
            row.pop()
        if not row:
            yield from flush()
            header, body = None, []
            continue
        if header is None:
            header = ["" if v is None else str(v) for v in row]
            header_row = row_number
        else:
            body.append(row)
    yield from flush()


# --------------------------------------------------------------------------- PDF

def _ocr_image(image: Any, limits: ReadLimits) -> str:
    import pytesseract  # optional

    return pytesseract.image_to_string(image, lang=limits.ocr_language)


def _ocr_available() -> bool:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


def read_pdf(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="pdf")
    try:
        import pdfplumber
    except ImportError:
        yield _issue(base, "pdfplumber is not installed; cannot read PDF files.")
        return
    try:
        pdf = pdfplumber.open(path)
    except Exception as error:  # pdfminer raises many types for corrupt files
        yield _issue(base, f"Unreadable or corrupted PDF: {error}")
        return

    ocr_pages: list[int] = []
    with pdf:
        if not pdf.pages:
            yield _issue(base, "PDF has no pages.")
            return
        for number, page in enumerate(pdf.pages, start=1):
            ref = base.model_copy(update={"page": number})
            try:
                text = page.extract_text() or ""
            except Exception as error:
                yield _issue(ref, f"Text extraction failed on page {number}: {error}", "warning")
                text = ""
            try:
                for table in page.extract_tables() or []:
                    rows = [list(r) for r in table if r and any(c not in (None, "") for c in r)]
                    if len(rows) >= 2:
                        yield TableBlock(
                            header=["" if c is None else str(c).strip() for c in rows[0]],
                            rows=[[_cell(c) for c in r] for r in rows[1:]],
                            source=ref.model_copy(update={"method": "table"}),
                        )
            except Exception as error:
                yield _issue(ref, f"Table extraction failed on page {number}: {error}", "warning")
            if text.strip():
                yield TextBlock(text=text[: limits.max_text_chars_per_block], source=ref)
            else:
                ocr_pages.append(number)
            page.flush_cache()  # free per-page objects for long PDFs

    if not ocr_pages:
        return
    if not _ocr_available():
        yield _issue(
            base,
            f"{len(ocr_pages)} page(s) have no text layer (scanned?) and OCR is not available. "
            "Install Tesseract and pytesseract to read them. Pages: "
            + ", ".join(map(str, ocr_pages[:20])),
            "warning",
        )
        return
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(str(path))
        for number in ocr_pages:
            image = document[number - 1].render(scale=limits.ocr_dpi / 72).to_pil()
            text = _ocr_image(image, limits)
            if text.strip():
                yield TextBlock(
                    text=text[: limits.max_text_chars_per_block],
                    source=base.model_copy(update={"page": number, "method": "ocr"}),
                )
    except Exception as error:
        yield _issue(base, f"OCR failed: {error}", "warning")


# ------------------------------------------------------------------------- Excel

def read_xlsx(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="xlsx")
    try:
        import openpyxl
    except ImportError:
        yield _issue(base, "openpyxl is not installed; cannot read .xlsx files.")
        return
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as error:
        yield _issue(base, f"Unreadable or corrupted Excel workbook: {error}")
        return
    try:
        for sheet in workbook.worksheets:
            ref = base.model_copy(update={"sheet": sheet.title})
            rows = (list(r) for r in sheet.iter_rows(values_only=True))
            yield from _rows_to_tables(rows, ref, limits)
    finally:
        workbook.close()


def read_xls(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="xls")
    try:
        import xlrd
    except ImportError:
        yield _issue(base, "xlrd is not installed; cannot read legacy .xls files.")
        return
    try:
        book = xlrd.open_workbook(path, on_demand=True)
    except Exception as error:
        yield _issue(base, f"Unreadable or corrupted .xls workbook: {error}")
        return
    try:
        for index in range(book.nsheets):
            sheet = book.sheet_by_index(index)
            ref = base.model_copy(update={"sheet": sheet.name})
            rows = (sheet.row_values(r) for r in range(sheet.nrows))
            yield from _rows_to_tables(rows, ref, limits)
            book.unload_sheet(index)
    finally:
        book.release_resources()


# --------------------------------------------------------------------------- CSV

def _open_text(path: Path) -> io.TextIOWrapper:
    """Open text trying UTF-8 first, then cp1252 (common for Excel exports)."""
    with path.open("rb") as handle:
        sample = handle.read(65536)
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            sample.decode(encoding)
            return path.open("r", encoding=encoding, newline="")
        except UnicodeDecodeError:
            continue
    return path.open("r", encoding="latin-1", newline="")


def read_csv(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="csv")
    try:
        handle = _open_text(path)
    except OSError as error:
        yield _issue(base, f"Cannot open CSV: {error}")
        return
    with handle:
        sample = handle.read(65536)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        try:
            yield from _rows_to_tables(csv.reader(handle, dialect), base, limits)
        except csv.Error as error:
            yield _issue(base, f"Malformed CSV: {error}")


# -------------------------------------------------------------------------- Word

def read_docx(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="docx")
    try:
        import docx
    except ImportError:
        yield _issue(base, "python-docx is not installed; cannot read .docx files.")
        return
    try:
        document = docx.Document(str(path))
    except Exception as error:
        yield _issue(base, f"Unreadable or corrupted Word document: {error}")
        return
    buffer: list[str] = []
    start = 1
    for number, paragraph in enumerate(document.paragraphs, start=1):
        if paragraph.text.strip():
            buffer.append(paragraph.text)
        if sum(map(len, buffer)) > limits.max_text_chars_per_block:
            yield TextBlock(text="\n".join(buffer), source=base.model_copy(update={"path": f"paragraphs {start}-{number}"}))
            buffer, start = [], number + 1
    if buffer:
        yield TextBlock(text="\n".join(buffer), source=base.model_copy(update={"path": f"paragraphs {start}-end"}))
    for index, table in enumerate(document.tables, start=1):
        rows = [[_cell(c.text) for c in row.cells] for row in table.rows]
        ref = base.model_copy(update={"path": f"table {index}"})
        yield from _rows_to_tables(iter(rows), ref, limits)


# -------------------------------------------------------------------------- Text

def read_txt(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="txt")
    try:
        handle = _open_text(path)
    except OSError as error:
        yield _issue(base, f"Cannot open text file: {error}")
        return
    with handle:
        buffer: list[str] = []
        size = 0
        start = 1
        for number, line in enumerate(handle, start=1):
            buffer.append(line.rstrip("\r\n"))
            size += len(line)
            if size >= limits.max_text_chars_per_block:
                yield TextBlock(text="\n".join(buffer), source=base.model_copy(update={"path": f"lines {start}-{number}"}))
                buffer, size, start = [], 0, number + 1
        if buffer:
            yield TextBlock(text="\n".join(buffer), source=base.model_copy(update={"path": f"lines {start}-end"}))


# -------------------------------------------------------------------------- JSON

def _flatten_json(value: Any, pointer: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield from _flatten_json(item, f"{pointer}/{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _flatten_json(item, f"{pointer}/{index}")
    else:
        yield pointer or "/", value


def read_json(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="json")
    if path.stat().st_size > limits.max_json_bytes:
        yield _issue(base, f"JSON file larger than {limits.max_json_bytes} bytes; not read.")
        return
    try:
        with _open_text(path) as handle:
            data = json.load(handle)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        yield _issue(base, f"Invalid JSON: {error}")
        return
    # A list of flat records becomes a table; anything else becomes key/value rows.
    if isinstance(data, list) and data and all(isinstance(r, dict) for r in data):
        header = list(dict.fromkeys(k for r in data for k in r))
        if all(not isinstance(v, (dict, list)) for r in data for v in r.values()):
            yield TableBlock(
                header=header,
                rows=[[_cell(r.get(h)) for h in header] for r in data[: limits.max_rows_per_table]],
                source=base.model_copy(update={"path": "/", "method": "table"}),
            )
            return
    rows = [[p, _cell(v)] for p, v in _flatten_json(data)]
    yield TableBlock(
        header=["key", "value"],
        rows=rows[: limits.max_rows_per_table],
        source=base.model_copy(update={"path": "/", "method": "key_value"}),
    )


# --------------------------------------------------------------------------- XML

def read_xml(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    """Stream XML with iterparse; leaf elements and attributes become key/value rows.

    The stdlib parser does not resolve external entities, so XXE is not a risk;
    entity-expansion bombs are bounded by the row limit.
    """
    base = SourceRef(file=name, kind="xml")
    rows: list[list[Any]] = []
    stack: list[str] = []
    try:
        for event, element in ET.iterparse(path, events=("start", "end")):
            tag = element.tag.split("}")[-1]
            if event == "start":
                stack.append(tag)
                for key, value in element.attrib.items():
                    rows.append(["/" + "/".join(stack) + f"@{key.split('}')[-1]}", _cell(value)])
                continue
            text = (element.text or "").strip()
            if text and len(element) == 0:
                rows.append(["/" + "/".join(stack), text])
            stack.pop()
            element.clear()
            if len(rows) >= limits.max_rows_per_table:
                yield _issue(base, "XML row limit reached; remaining content not read.", "warning")
                break
    except ET.ParseError as error:
        yield _issue(base, f"Malformed XML: {error}")
        if not rows:
            return
    yield TableBlock(
        header=["key", "value"], rows=rows, source=base.model_copy(update={"path": "/", "method": "key_value"})
    )


# ------------------------------------------------------------------------ Images

def read_image(path: Path, name: str, limits: ReadLimits) -> Iterator[Block]:
    base = SourceRef(file=name, kind="image", method="ocr")
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        yield _issue(base, "Pillow is not installed; cannot read images.")
        return
    try:
        with Image.open(path) as image:
            image.verify()  # detects truncated/corrupt files
        image = Image.open(path)
    except (UnidentifiedImageError, OSError) as error:
        yield _issue(base, f"Unreadable or corrupted image: {error}")
        return
    if not _ocr_available():
        yield _issue(base, "OCR is not available (install Tesseract and pytesseract); image text not read.")
        return
    try:
        text = _ocr_image(image, limits)
    except Exception as error:
        yield _issue(base, f"OCR failed: {error}")
        return
    if text.strip():
        yield TextBlock(text=text[: limits.max_text_chars_per_block], source=base)
    else:
        yield _issue(base, "OCR found no text in the image.", "warning")


# --------------------------------------------------------------------------- ZIP

def read_zip(path: Path, name: str, limits: ReadLimits, depth: int = 0) -> Iterator[Block]:
    base = SourceRef(file=name, kind="zip")
    if depth >= limits.max_zip_depth:
        yield _issue(base, "Nested archive depth limit reached; inner archive skipped.", "warning")
        return
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as error:
        yield _issue(base, f"Unreadable or corrupted ZIP archive: {error}")
        return
    with archive, tempfile.TemporaryDirectory(prefix="carbonlens_zip_") as tmp:
        members = [m for m in archive.infolist() if not m.is_dir()]
        if len(members) > limits.max_zip_members:
            yield _issue(base, f"ZIP has {len(members)} files; only the first {limits.max_zip_members} are read.", "warning")
            members = members[: limits.max_zip_members]
        total = sum(m.file_size for m in members)
        if total > limits.max_zip_total_uncompressed:
            yield _issue(base, "ZIP uncompressed size exceeds the limit (possible zip bomb); not read.")
            return
        for index, member in enumerate(members):
            inner = PurePosixPath(member.filename)
            if inner.is_absolute() or ".." in inner.parts or inner.name.startswith("."):
                yield _issue(base.model_copy(update={"path": member.filename}), "Skipped unsafe or hidden archive path.", "warning")
                continue
            target = Path(tmp) / f"{index}_{inner.name}"
            try:
                with archive.open(member) as source, target.open("wb") as sink:
                    shutil.copyfileobj(source, sink, 1024 * 1024)
            except (zipfile.BadZipFile, OSError, RuntimeError) as error:  # RuntimeError: encrypted
                yield _issue(base.model_copy(update={"path": member.filename}), f"Cannot extract member: {error}")
                continue
            display = f"{name}!{member.filename}"
            yield from read_file(target, display_name=display, limits=limits, _depth=depth + 1)
            target.unlink(missing_ok=True)


# ---------------------------------------------------------------------- dispatch

_READERS = {
    "pdf": read_pdf,
    "xlsx": read_xlsx,
    "xls": read_xls,
    "csv": read_csv,
    "docx": read_docx,
    "txt": read_txt,
    "json": read_json,
    "xml": read_xml,
    "image": read_image,
}


def read_file(
    path: str | Path,
    display_name: str | None = None,
    limits: ReadLimits | None = None,
    _depth: int = 0,
) -> Iterator[Block]:
    """Detect the type of ``path`` and stream its blocks."""
    path = Path(path)
    limits = limits or ReadLimits()
    name = display_name or path.name
    if not path.is_file():
        yield _issue(SourceRef(file=name, kind="unknown"), "File not found.")
        return
    if path.stat().st_size == 0:
        yield _issue(SourceRef(file=name, kind="unknown"), "File is empty.")
        return
    kind: FileKind = detect_kind(path)
    if kind == "zip":
        yield from read_zip(path, name, limits, depth=_depth)
        return
    reader = _READERS.get(kind)
    if reader is None:
        yield _issue(
            SourceRef(file=name, kind="unknown"),
            "Unsupported or unrecognised file type (content does not match a supported format).",
        )
        return
    yield from reader(path, name, limits)


def read_files(paths: list[str | Path], limits: ReadLimits | None = None) -> Iterator[Block]:
    """Read several uploads in one batch."""
    for path in paths:
        yield from read_file(path, limits=limits)
