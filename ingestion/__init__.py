"""Multi-format document ingestion with source traceability."""

from ingestion.detect import detect_kind
from ingestion.models import FileReport, ReadIssue, SourceRef, TableBlock, TextBlock
from ingestion.readers import ReadLimits, read_file, read_files

__all__ = [
    "FileReport",
    "ReadIssue",
    "ReadLimits",
    "SourceRef",
    "TableBlock",
    "TextBlock",
    "detect_kind",
    "read_file",
    "read_files",
]
