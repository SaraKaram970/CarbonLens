from carbonlens.config import path
from carbonlens.ingestion.loaders import load_upload
from carbonlens.ingestion.validation import validate


def _codes(issues):
    return {i.code for i in issues}


def test_reference_plant_has_no_errors(results):
    assert not [i for i in results.issues if i.severity == "error"]
    assert results.factory.excluded_rows == 0
    assert len(results.factory.production.month.unique()) == 12


def test_energy_errors_detected():
    up = load_upload(path("factory_inputs") / "test_uploads" / "energy_with_errors.csv")
    issues, tables = validate(up)
    codes = _codes(issues)
    assert {"missing_unit", "missing_date", "negative", "duplicate"} <= codes
    q = [i for i in issues if i.code == "missing_unit"][0]
    assert q.question and q.options          # a question, not a guess
    assert (~tables["Energy"]["_ok"]).sum() >= 3


def test_production_errors_detected():
    up = load_upload(path("factory_inputs") / "test_uploads" / "production_with_errors.csv")
    issues, _ = validate(up)
    codes = _codes(issues)
    assert {"inconsistent_production", "invalid_value", "missing_data_type", "missing_month"} <= codes
