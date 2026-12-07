import json
import zipfile

import docx
import openpyxl
import pytest

from ingestion import detect_kind, read_file
from ingestion.normalize import convert, extract_candidates, match_field, parse_number


@pytest.fixture()
def files(tmp_path):
    xlsx = tmp_path / "energy.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2025"
    for row in [["Item", "Value", "Unit"], ["Annual production", 50000, "t"],
                ["Electricity consumption", 21000, "MWh"], ["Energy intensity (GJ/t)", 5.1, "GJ/t"]]:
        ws.append(row)
    wb.save(xlsx)
    csv = tmp_path / "gas.csv"
    csv.write_text("Month;Natural gas (m3)\n2025-01;1.000.000\n2025-02;1.100.000\n", encoding="utf-8")
    word = tmp_path / "notes.docx"
    document = docx.Document()
    document.add_paragraph("The plant uses an electric arc furnace. Steel production of 49,800 tonnes.")
    document.save(word)
    js = tmp_path / "meter.json"
    js.write_text(json.dumps({"site": {"electricity": {"value": 21000, "unit": "MWh"}}}), encoding="utf-8")
    xml = tmp_path / "plant.xml"
    xml.write_text("<plant><cn_code>7208 10 00</cn_code></plant>", encoding="utf-8")
    txt = tmp_path / "memo.txt"
    txt.write_text("Natural gas consumption was 2.1 million m3 last year.", encoding="utf-8")
    archive = tmp_path / "bundle.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(csv, "inner/gas.csv")
        z.writestr("../evil.txt", "should be skipped")
    bad_pdf = tmp_path / "bad.pdf"
    bad_pdf.write_bytes(b"%PDF-1.4 not really")
    fake_xlsx = tmp_path / "fake.xlsx"
    fake_xlsx.write_text("a,b\n1,2\n", encoding="utf-8")
    return {"xlsx": xlsx, "csv": csv, "docx": word, "json": js, "xml": xml, "txt": txt,
            "zip": archive, "bad_pdf": bad_pdf, "fake_xlsx": fake_xlsx}


def test_detects_kind_from_content(files):
    assert detect_kind(files["xlsx"]) == "xlsx"
    assert detect_kind(files["docx"]) == "docx"
    assert detect_kind(files["zip"]) == "zip"
    assert detect_kind(files["bad_pdf"]) == "pdf"
    assert detect_kind(files["fake_xlsx"]) == "unknown"  # extension lies


def test_every_reader_keeps_source(files):
    for key in ("xlsx", "csv", "docx", "json", "xml", "txt"):
        blocks = [b for b in read_file(files[key]) if b.type != "issue"]
        assert blocks, key
        assert all(b.source.file == files[key].name for b in blocks)
    sheet = next(b for b in read_file(files["xlsx"]) if b.type == "table")
    assert sheet.source.sheet == "2025"


def test_corrupt_and_unsafe_inputs_become_issues(files):
    issues = [b for b in read_file(files["bad_pdf"]) if b.type == "issue"]
    assert issues and issues[0].severity == "error"
    assert any(b.type == "issue" for b in read_file(files["fake_xlsx"]))
    blocks = list(read_file(files["zip"]))
    assert any(b.type == "issue" and "unsafe" in b.message for b in blocks)
    assert any(b.type == "table" and b.source.file.endswith("!inner/gas.csv") for b in blocks)


@pytest.mark.parametrize("raw,expected", [
    ("1,234.5", 1234.5), ("1.234,5", 1234.5), ("12,5", 12.5), ("1 234", 1234.0),
    ("2.1 million", 2_100_000.0), (" n/a ", None),
])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_labels_must_name_the_field():
    assert match_field("Natural gas consumption 2025 (Nm3)") == "natural_gas"
    assert match_field("Perm, Lysva Metallurgical Plant") is None
    assert match_field("Energy intensity (GJ/t)") is None
    assert match_field("Gas cons. plant 2", {"gas cons plant 2": "natural_gas"}) == "natural_gas"


def test_units_are_normalised_or_flagged():
    assert convert("electricity", 2000, "kwh")[:2] == (2.0, "MWh")
    assert convert("production", 3, "kt")[:2] == (3000, "t")
    value, unit, notes, confirm = convert("natural_gas", 100, "mmbtu")
    assert unit == "GJ" and confirm and "calorific" in notes[0]
    assert convert("natural_gas", 5, None)[3] is True


def test_extraction_with_provenance_and_monthly_sum(files):
    blocks = [b for key in ("xlsx", "csv", "docx", "txt") for b in read_file(files[key])]
    result = extract_candidates(blocks)
    by_field = {}
    for c in result.candidates:
        by_field.setdefault(c.field, []).append(c)
    assert {c.value for c in by_field["production"]} == {50000, 49800}
    electricity = by_field["electricity"][0]
    assert electricity.value == 21000 and electricity.unit == "MWh" and electricity.source.row == 3
    summed = next(c for c in by_field["natural_gas"] if c.method == "derived_sum")
    assert summed.value == 2_100_000 and summed.needs_confirmation
    assert "EAF" in result.process_routes
    assert not any(c.raw_label and "intensity" in c.raw_label.lower() for c in result.candidates)
