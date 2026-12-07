"""Parse the official IAC Assessment Recommendation Code (ARC) list.

Source: "IAC Assessment Recommendation Codes (ARC), Version 21.1, January
2022", Rutgers University (data/training/arc_source/ARC_List_V21.1.pdf,
downloaded from https://itac.university/file/technical/ARC%20List%20-%20V21.1.pdf).

Produces ``{code: {"description", "category", "subcategory", "group"}}`` where
category/subcategory/group are the hierarchy headings (e.g. 2.2 Thermal
Systems > 2.24 HEAT RECOVERY > 2.241 Flue Gas - Recuperation).
"""

from __future__ import annotations

import json
from pathlib import Path
import re

from ingestion.models import TextBlock
from ingestion.readers import read_file


ROOT = Path(__file__).resolve().parents[1]
ARC_PDF = ROOT / "data" / "training" / "arc_source" / "ARC_List_V21.1.pdf"
ARC_JSON = ROOT / "data" / "training" / "derived" / "arc_codes.json"

_LINE = re.compile(r"^\s*(\d\.\d{1,4})\s+(\S.*?)\s*$")


def format_code(raw: object) -> str | None:
    """Normalise an ITAC ARC2 value (stored as float, e.g. 2.411) to '2.4110'."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not 2 <= value < 5 or value == int(value):
        return None
    return f"{value:.4f}"


def parse_arc_pdf(path: Path = ARC_PDF) -> dict[str, dict[str, str]]:
    lines: list[str] = []
    for block in read_file(path):
        if isinstance(block, TextBlock):
            if re.search(r"\.{8,}", block.text):  # table of contents page
                continue
            lines.extend(block.text.splitlines())

    headings: dict[str, str] = {}
    codes: dict[str, dict[str, str]] = {}
    last_full: str | None = None
    for line in lines:
        match = _LINE.match(line)
        if not match:
            # Continuation of a wrapped full-code description (upper-case text).
            text = line.strip()
            if last_full and text and text.upper() == text and not text[0].isdigit() and len(text) < 80 \
                    and "IAC Assessment" not in text:
                codes[last_full]["description"] += " " + text
            else:
                last_full = None
            continue
        code, text = match.group(1), " ".join(match.group(2).split())
        decimals = len(code.split(".")[1])
        if decimals == 4:
            codes[code] = {"description": text}
            last_full = code
        else:
            headings[code] = text
            last_full = None

    for code, entry in codes.items():
        entry["description"] = entry["description"].strip()
        entry["category"] = headings.get(code[:3], "")
        entry["subcategory"] = headings.get(code[:4], "")
        entry["group"] = headings.get(code[:5], "")
    return codes


def load_arc_codes(rebuild: bool = False) -> dict[str, dict[str, str]]:
    if ARC_JSON.is_file() and not rebuild:
        return json.loads(ARC_JSON.read_text(encoding="utf-8"))
    codes = parse_arc_pdf()
    ARC_JSON.parent.mkdir(parents=True, exist_ok=True)
    ARC_JSON.write_text(json.dumps(codes, indent=1, ensure_ascii=False), encoding="utf-8")
    return codes
