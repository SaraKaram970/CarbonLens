"""Turn extracted blocks into typed, unit-normalised candidate values.

A *candidate* is one possible value for one field, with the source it came
from. Several candidates for the same field are normal (the agent reconciles
them); a field with no candidate is reported as missing; nothing is invented.

Target fields follow the engine contract ``schemas.calculation_schema.
CalculationInput`` (cn_code, year, production, natural_gas, electricity,
shipment_tonnes) plus context used by the recommendation AI.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Literal

from pydantic import BaseModel, Field

from ingestion.models import Block, SourceRef, TableBlock, TextBlock


# Units accepted by engine/validation.py (_KNOWN_UNITS) are the normalisation targets.
ENGINE_FIELDS = ("production", "natural_gas", "electricity")

FieldName = Literal[
    "cn_code", "year", "production", "natural_gas", "electricity", "shipment_tonnes",
    "fuel_oil", "coal", "process_route", "plant_name", "country",
]

# (aliases, unit family). Aliases are matched as whole words, case-insensitive.
FIELD_ALIASES: dict[str, tuple[list[str], str]] = {
    "production": ([
        "production", "production volume", "annual production", "output", "crude steel",
        "steel production", "steel produced", "tonnes produced", "production quantity",
    ], "mass"),
    "natural_gas": ([
        "natural gas", "natural gas consumption", "gas consumption", "ng consumption", "ng",
        "gas use", "gas used",
    ], "gas"),
    "electricity": ([
        "electricity", "electricity consumption", "electrical energy", "power consumption",
        "electricity use", "electricity used", "grid electricity", "electric power",
    ], "electricity"),
    "shipment_tonnes": ([
        "shipment", "shipment tonnes", "shipped to eu", "exports to eu", "export quantity",
        "eu exports", "quantity exported",
    ], "mass"),
    "fuel_oil": (["fuel oil", "heavy fuel oil", "hfo", "diesel", "gasoil"], "fuel"),
    "coal": (["coal", "coke", "coking coal", "pci coal"], "fuel"),
    "cn_code": (["cn code", "cn", "hs code", "commodity code", "taric code", "cn8"], "code"),
    "year": (["reporting year", "year", "reporting period", "fiscal year"], "year"),
    "plant_name": (["plant name", "site", "installation", "facility", "plant"], "text"),
    "country": (["country", "plant country"], "text"),
}

PROCESS_ROUTES = {
    "BF-BOF": [r"\bbf[-\s/]?bof\b", r"blast furnace", r"basic oxygen"],
    "EAF": [r"\beaf\b", r"electric arc furnace"],
    "DRI-EAF": [r"\bdri\b", r"direct reduc", r"\bhbi\b"],
    "Foundry": [r"\bfoundry\b", r"\bcasting"],
    "Rolling/finishing": [r"rolling mill", r"hot strip", r"cold roll", r"galvaniz"],
}


class Candidate(BaseModel):
    field: str
    value: float | int | str
    unit: str | None = None
    raw_value: str
    raw_unit: str | None = None
    raw_label: str | None = None
    source: SourceRef
    method: Literal["key_value", "table_column", "derived_sum", "text_pattern", "user", "memory"]
    confidence: float = Field(ge=0, le=1)
    needs_confirmation: bool = False
    notes: list[str] = Field(default_factory=list)


class AmbiguousTable(BaseModel):
    """A table column that matches a field but holds many entities' values."""

    field: str
    source: SourceRef
    header: str
    row_count: int
    sample: list[Any]


# ------------------------------------------------------------------- numbers

_SCALE_WORDS = {
    "thousand": 1e3, "k": 1e3, "million": 1e6, "mn": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9,
}
_NUMBER = re.compile(r"[-+]?\d[\d\s,.'’]*")


def parse_number(raw: Any) -> float | None:
    """Parse 1,234.5 / 1.234,5 / 1 234 / 12.5k into a float. Returns None if unsure."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip().lower().replace(" ", " ")
    match = _NUMBER.search(text)
    if not match:
        return None
    token = match.group().strip().replace(" ", "").replace("'", "").replace("’", "")
    if "," in token and "." in token:
        token = token.replace(",", "") if token.rfind(".") > token.rfind(",") else token.replace(".", "").replace(",", ".")
    elif "," in token:
        head, _, tail = token.rpartition(",")
        # 1,234 / 12,345,678 are thousands; 12,5 is a decimal comma.
        token = token.replace(",", "") if len(tail) == 3 else head.replace(",", "") + "." + tail
    elif token.count(".") > 1:
        token = token.replace(".", "")
    try:
        value = float(token.rstrip(".,"))
    except ValueError:
        return None
    rest = text[match.end():].strip()
    word = re.match(r"(thousand|million|billion|mn|bn)\b", rest)
    if word:
        value *= _SCALE_WORDS[word.group(1)]
    return value


# --------------------------------------------------------------------- units

# unit token -> (family, target unit, factor to target, needs_confirmation note)
_UNITS: dict[str, tuple[str, str, float, str | None]] = {
    "t": ("mass", "t", 1, None), "tonne": ("mass", "t", 1, None), "tonnes": ("mass", "t", 1, None),
    "ton": ("mass", "t", 1, "'ton' may mean short ton (0.907 t); confirm it is metric tonnes"),
    "tons": ("mass", "t", 1, "'tons' may mean short tons (0.907 t); confirm it is metric tonnes"),
    "mt": ("mass", "t", 1, "'mt' is ambiguous (metric tonne or megatonne); confirm"),
    "kt": ("mass", "t", 1e3, None), "kilotonnes": ("mass", "t", 1e3, None),
    "mtpa": ("mass", "t", 1e6, "Mtpa is usually capacity, not production; confirm"),
    "kg": ("mass", "t", 1e-3, None),
    "kwh": ("electricity", "MWh", 1e-3, None), "mwh": ("electricity", "MWh", 1, None),
    "gwh": ("electricity", "MWh", 1e3, None), "twh": ("electricity", "MWh", 1e6, None),
    "m3": ("gas", "m3", 1, None), "m³": ("gas", "m3", 1, None), "cubic meters": ("gas", "m3", 1, None),
    "nm3": ("gas", "m3", 1, "Nm3 (0 °C) differs from m3 at the engine's reference conditions by ~5%; confirm"),
    "sm3": ("gas", "m3", 1, "Sm3 reference conditions not stated; confirm"),
    "thousand m3": ("gas", "m3", 1e3, None), "1000 m3": ("gas", "m3", 1e3, None),
    "million m3": ("gas", "m3", 1e6, None), "mcm": ("gas", "m3", 1e6, None),
    # Energy units for gas cannot become m3 without a documented calorific value.
    "gj": ("gas_energy", "GJ", 1, None), "tj": ("gas_energy", "GJ", 1e3, None),
    "mmbtu": ("gas_energy", "GJ", 1.055056, None), "therm": ("gas_energy", "GJ", 0.105506, None),
}
_UNIT_PATTERN = re.compile(
    r"(thousand m3|1000 m3|million m3|cubic meters|kilotonnes|tonnes|tonne|tons|ton|mtpa|mmbtu|therm|"
    r"kwh|mwh|gwh|twh|nm3|sm3|mcm|m3|m³|gj|tj|kt|kg|mt|t)\b",
    re.IGNORECASE,
)


def find_unit(text: Any, whole: bool = False) -> str | None:
    """Find a unit token in text; ``whole=True`` requires the text to be just the unit."""
    if text is None:
        return None
    cleaned = str(text).lower().replace("m^3", "m3").strip(" ()[].,;:")
    if whole:
        return cleaned if _UNIT_PATTERN.fullmatch(cleaned) else None
    match = _UNIT_PATTERN.search(cleaned)
    return match.group(1).lower() if match else None


_INTENSITY = re.compile(
    r"/\s*(t|tonne|ton|unit|1\s?,?000|kg|m3|nm3)\b|\bper\s+(tonne|ton|t|unit)\b|intensity|"
    r"needed to produce|\bfactor\b|%|percent|share",
    re.IGNORECASE,
)


def is_intensity(label: Any) -> bool:
    """True when a label describes a ratio (GJ/t, kWh per tonne, %), not an annual total."""
    return bool(label) and bool(_INTENSITY.search(str(label)))


def convert(field: str, value: float, raw_unit: str | None) -> tuple[float, str | None, list[str], bool]:
    """Return (value, normalised unit, notes, needs_confirmation)."""
    family = FIELD_ALIASES.get(field, ([], ""))[1]
    if raw_unit is None:
        return value, None, ["No unit found next to the value."], True
    spec = _UNITS.get(raw_unit.lower())
    if spec is None:
        return value, raw_unit, [f"Unrecognised unit {raw_unit!r}."], True
    unit_family, target, factor, note = spec
    notes = [note] if note else []
    if field == "natural_gas" and unit_family == "gas_energy":
        return (
            value * factor, target,
            ["Gas reported as energy; converting to m3 needs the documented net calorific value "
             "of your gas supply. Not converted."],
            True,
        )
    if family in ("mass", "gas", "electricity") and unit_family != family:
        return value, raw_unit, [f"Unit {raw_unit!r} does not fit {field}."], True
    if family == "fuel":
        return value, raw_unit, notes, bool(note)
    return value * factor, target, notes, bool(note)


# ------------------------------------------------------------------- matching

def _norm(text: Any) -> str:
    return " ".join(re.sub(r"[^a-z0-9³ ]+", " ", str(text).lower()).split())


normalize_label = _norm


def match_field(label: Any, extra_aliases: dict[str, str] | None = None) -> str | None:
    """Return the field a label refers to, preferring the longest alias match.

    A label must essentially *be* the field name: after removing a bracketed unit,
    the alias may be followed by at most three short words ("Natural gas consumption
    2024 (m3)" matches; "Perm, Lysva Metallurgical Plant" does not).
    """
    if label is None:
        return None
    if extra_aliases and normalize_label(label) in extra_aliases:
        return extra_aliases[normalize_label(label)]  # learned from a person's correction
    if is_intensity(label):
        return None
    text = _norm(re.sub(r"[(\[].*?[)\]]", " ", str(label)))
    if not text or len(text) > 60:
        return None
    best: tuple[int, str] | None = None
    for field, (aliases, _) in FIELD_ALIASES.items():
        for alias in aliases:
            if re.match(rf"(?:annual |total |yearly )?{re.escape(alias)}(?:\s+\S+){{0,3}}$", text):
                if best is None or len(alias) > best[0]:
                    best = (len(alias), field)
    return best[1] if best else None


_CN_CODE = re.compile(r"\b(\d{4})(?:\s?(\d{2}))?(?:\s?(\d{2}))?(?:\s?(\d{2}))?\b")
_PERIOD_HEADERS = re.compile(r"^(month|period|date|quarter|week)$|^(jan|feb|mar|q[1-4])", re.I)


def _cn(raw: Any) -> str | None:
    match = _CN_CODE.search(str(raw))
    if not match:
        return None
    return " ".join(p for p in match.groups() if p)


def make_candidate(field: str, raw: Any, raw_unit: str | None, label: Any, source: SourceRef,
          method: str, confidence: float) -> Candidate | None:
    family = FIELD_ALIASES[field][1]
    if family == "code":
        code = _cn(raw)
        return code and Candidate(field=field, value=code, raw_value=str(raw), raw_label=str(label),
                                  source=source, method=method, confidence=confidence)
    if family == "year":
        number = parse_number(raw)
        if number is None or not 1990 <= number <= 2100 or number != int(number):
            return None
        return Candidate(field=field, value=int(number), raw_value=str(raw), raw_label=str(label),
                         source=source, method=method, confidence=confidence)
    if family == "text":
        if raw is None or parse_number(raw) is not None and not re.search("[a-zA-Z]", str(raw)):
            return None
        return Candidate(field=field, value=str(raw).strip(), raw_value=str(raw), raw_label=str(label),
                         source=source, method=method, confidence=confidence)
    number = parse_number(raw)
    if number is None:
        return None
    raw_unit = raw_unit or find_unit(label) or find_unit(raw)
    value, unit, notes, confirm = convert(field, number, raw_unit)
    return Candidate(
        field=field, value=value, unit=unit, raw_value=str(raw), raw_unit=raw_unit,
        raw_label=str(label), source=source, method=method,
        confidence=confidence * (0.7 if confirm else 1.0), needs_confirmation=confirm, notes=notes,
    )


# --------------------------------------------------------------------- tables

def _table_candidates(
    block: TableBlock, aliases: dict[str, str] | None
) -> tuple[list[Candidate], list[AmbiguousTable]]:
    candidates: list[Candidate] = []
    ambiguous: list[AmbiguousTable] = []
    header = block.header
    unit_col = next((i for i, h in enumerate(header) if _norm(h) in ("unit", "units", "uom")), None)

    # 1) key/value rows: first text cell names a field, a later cell holds the value.
    for offset, row in enumerate(block.rows):
        for i, cell in enumerate(row):
            if not isinstance(cell, str):
                continue
            field = match_field(cell, aliases)
            if field is None:
                break
            value_cell = None
            raw_unit = find_unit(row[unit_col]) if unit_col is not None and unit_col < len(row) else None
            for j in range(i + 1, len(row)):
                if j == unit_col or row[j] is None:
                    continue
                if isinstance(row[j], str) and parse_number(row[j]) is None and find_unit(row[j]):
                    raw_unit = raw_unit or find_unit(row[j])  # unit in its own cell
                    continue
                value_cell = row[j]
                break
            source = block.source.model_copy(update={"row": block.first_data_row + offset, "column": str(cell), "method": "key_value"})
            candidate = make_candidate(field, value_cell, raw_unit, cell, source, "key_value", 0.9)
            if candidate:
                candidates.append(candidate)
            break

    # 2) columns: header names a field.
    period_col = next((i for i, h in enumerate(header) if _PERIOD_HEADERS.search(_norm(h) or "")), None)
    for col, title in enumerate(header):
        field = match_field(title, aliases)
        if field is None or col == unit_col:
            continue
        values = [(r, row[col]) for r, row in enumerate(block.rows) if col < len(row) and row[col] is not None]
        if not values:
            continue
        family = FIELD_ALIASES[field][1]
        if len(values) == 1:
            r, raw = values[0]
            row_unit = find_unit(block.rows[r][unit_col]) if unit_col is not None and unit_col < len(block.rows[r]) else None
            source = block.source.model_copy(update={"row": block.first_data_row + r, "column": title, "method": "table"})
            candidate = make_candidate(field, raw, row_unit, title, source, "table_column", 0.85)
            if candidate:
                candidates.append(candidate)
        elif period_col is not None and family in ("mass", "gas", "electricity"):
            numbers = [parse_number(v) for _, v in values]
            if all(n is not None for n in numbers):
                total = sum(numbers)  # type: ignore[arg-type]
                source = block.source.model_copy(update={"column": title, "method": "table"})
                candidate = make_candidate(field, total, None, title, source, "derived_sum", 0.6)
                if candidate:
                    candidate.needs_confirmation = True
                    candidate.notes.append(
                        f"Sum of {len(numbers)} periodic rows (column {header[period_col]!r}); "
                        "confirm the rows cover exactly one reporting year."
                    )
                    candidates.append(candidate)
        else:
            ambiguous.append(AmbiguousTable(
                field=field, source=block.source.model_copy(update={"column": title}), header=title,
                row_count=len(values), sample=[v for _, v in values[:5]],
            ))
    return candidates, ambiguous


# ----------------------------------------------------------------------- text

def _text_candidates(block: TextBlock) -> list[Candidate]:
    candidates: list[Candidate] = []
    text = block.text
    for field, (aliases, family) in FIELD_ALIASES.items():
        if family not in ("mass", "gas", "electricity", "code"):
            continue
        for alias in sorted(aliases, key=len, reverse=True):
            if len(alias) < 4:  # short aliases ("ng", "cn") are too noisy in prose
                continue
            if family == "code":
                pattern = rf"\b{re.escape(alias)}\b\s*[:\-]?\s*(\d{{4}}(?:\s?\d{{2}}){{0,3}})"
            else:
                pattern = (
                    rf"\b{re.escape(alias)}\b[^.\d\n\-+]{{0,50}}?(?<![\d\-+])(\d[\d,.]*\d|\d)"
                    rf"\s*(thousand|million|billion)?\s*([a-zA-Z³0-9]+(?:\s?m3)?)?"
                )
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                raw = match.group(1) + (" " + match.group(2) if family != "code" and match.group(2) else "")
                unit = find_unit(match.group(3), whole=True) if family != "code" and match.group(3) else None
                following = text[match.end(): match.end() + 12]
                if family != "code":
                    unit_family = _UNITS[unit][0] if unit else None
                    fits = unit_family == family or (family == "gas" and unit_family == "gas_energy")
                    if is_intensity(following) or (unit and not fits):
                        continue
                line = text.count("\n", 0, match.start()) + 1
                where = f"{block.source.path}, text line {line}" if block.source.path else f"text line {line}"
                source = block.source.model_copy(update={"path": where})
                if family != "code" and unit is None:
                    continue  # a bare number in prose is too unreliable
                candidate = make_candidate(field, raw, unit, match.group(0)[:80], source, "text_pattern", 0.5)
                if candidate:
                    candidate.notes.append(f"Found in prose: {' '.join(match.group(0).split())[:120]!r}")
                    candidates.append(candidate)
            if candidates and candidates[-1].field == field:
                break  # longest alias matched; skip shorter overlapping aliases
    return candidates


def detect_process_routes(blocks: Iterable[TextBlock]) -> dict[str, list[SourceRef]]:
    found: dict[str, list[SourceRef]] = {}
    for block in blocks:
        lowered = block.text.lower()
        for route, patterns in PROCESS_ROUTES.items():
            if any(re.search(p, lowered) for p in patterns):
                found.setdefault(route, []).append(block.source)
    return found


class ExtractionResult(BaseModel):
    candidates: list[Candidate] = Field(default_factory=list)
    ambiguous: list[AmbiguousTable] = Field(default_factory=list)
    process_routes: dict[str, list[SourceRef]] = Field(default_factory=dict)


def extract_candidates(blocks: Iterable[Block], aliases: dict[str, str] | None = None) -> ExtractionResult:
    """Extract candidates from blocks. ``aliases`` are learned label->field mappings from memory."""
    result = ExtractionResult()
    texts: list[TextBlock] = []
    for block in blocks:
        if isinstance(block, TableBlock):
            found, ambiguous = _table_candidates(block, aliases)
            result.candidates.extend(found)
            result.ambiguous.extend(ambiguous)
        elif isinstance(block, TextBlock):
            texts.append(block)
            result.candidates.extend(_text_candidates(block))
    result.process_routes = detect_process_routes(texts)
    return result
