"""Data structures produced by document ingestion.

Every extracted item keeps a :class:`SourceRef` so any value that later reaches
the calculation engine can be traced back to a file, page/sheet and row/cell.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


FileKind = Literal[
    "pdf", "xlsx", "xls", "csv", "docx", "txt", "json", "xml", "image", "zip", "unknown"
]


class SourceRef(BaseModel):
    #Where a piece of extracted content came from

    file: str
    kind: FileKind
    page: int | None = None          # 1-based PDF page
    sheet: str | None = None         # Excel sheet name
    row: int | None = None           # 1-based row in a table / sheet / CSV
    column: str | None = None        # header or column letter
    path: str | None = None          # JSON pointer / XML path / ZIP member
    method: str = "text"             # text | table | ocr | key_value

    def label(self) -> str:
        parts = [self.file]
        if self.path:
            parts.append(self.path)
        if self.sheet:
            parts.append(f"sheet {self.sheet!r}")
        if self.page is not None:
            parts.append(f"p.{self.page}")
        if self.row is not None:
            parts.append(f"row {self.row}")
        if self.column:
            parts.append(f"col {self.column!r}")
        if self.method == "ocr":
            parts.append("OCR")
        return ", ".join(parts)


class TextBlock(BaseModel):
#A block of free text (a page, a paragraph group, a text file chunk)

    type: Literal["text"] = "text"
    text: str
    source: SourceRef


class TableBlock(BaseModel):
    """A table: one header row plus data rows, all as strings or numbers."""

    type: Literal["table"] = "table"
    header: list[str]
    rows: list[list[Any]]
    source: SourceRef
    first_data_row: int = 2          # row number (1-based) of rows[0] in the source


class ReadIssue(BaseModel):
    """A file or part of a file that could not be read."""

    type: Literal["issue"] = "issue"
    severity: Literal["error", "warning"]
    message: str
    source: SourceRef


Block = TextBlock | TableBlock | ReadIssue


class FileReport(BaseModel):
    """Summary of reading one file."""

    file: str
    kind: FileKind
    blocks: int = 0
    issues: list[ReadIssue] = Field(default_factory=list)

    @property
    def readable(self) -> bool:
        return not any(i.severity == "error" for i in self.issues) or self.blocks > 0
